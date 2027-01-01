"""INR estimates for squared-off NSE options. Daily rounding, no exercise or income tax."""
from decimal import Decimal as D, ROUND_HALF_UP
from statistics import mean
from pydantic import Field
import numpy as np
from shared.strategy import Contract


class Assumptions(Contract):
    capital: float = Field(default=100000, gt=0)
    brokerage: float = Field(default=0, ge=0)
    slippage_pct: float = Field(default=0, ge=0, lt=100)
    paths: int = Field(default=1000, ge=100, le=10000)


def cash(v):
    return float(D(str(v)).quantize(D("0.01"), rounding=ROUND_HALF_UP))


def settle(row, settings):
    buy = sell = slip = D(0)
    for trade in row["trades"]:
        entry, exit_price = (D(str(trade[k])) * trade["units"] for k in ("entry_price","exit_price"))
        if trade["side"] == "Sell":
            entry, exit_price = exit_price, entry
        buy += entry
        sell += exit_price
        slip += D(str(trade["slippage"]))
    orders = len(row["trades"]) * 2
    turnover = buy + sell
    brokerage = D(str(settings.brokerage)) * orders
    exchange = turnover * D("0.0003553")
    sebi = turnover * D("0.000001")
    ipft = turnover * D("0.000000001")
    fees = dict(brokerage=cash(brokerage), stt=cash(sell*D("0.0015")),
                stamp=cash(buy*D("0.00003")), exchange=cash(exchange), sebi=cash(sebi),
                ipft=cash(ipft), gst=cash((brokerage+exchange+sebi+ipft)*D("0.18")))
    charges = sum(D(str(v)) for v in fees.values())
    gross = D(str(cash(sell-buy+slip)))
    slippage = D(str(cash(slip)))
    row.update(buy=cash(buy), sell=cash(sell), orders=orders, fees=fees, charges=cash(charges),
               slippage=float(slippage), gross=float(gross), net=cash(gross-slippage-charges))


def drawdown(rows):
    balance = peak = worst = 0
    peak_day = rows[0]["day"]
    start = trough = recovered = None
    curve = []
    for r in rows:
        balance += round(r["net"] * 100)
        if balance >= peak:
            if trough and not recovered:
                recovered = r["day"]
            peak, peak_day = balance, r["day"]
        if peak-balance > worst:
            worst, start, trough, recovered = peak-balance, peak_day, r["day"], None
        curve.append(dict(day=r["day"], cumulative=balance/100, drawdown=(balance-peak)/100))
    return dict(max_dd=worst/100, peak=start, trough=trough, recovered=recovered,
                decline_days=(trough-start).days if trough else 0,
                recovery_days=(recovered-trough).days if recovered else None,
                underwater_days=(recovered-start).days if recovered else None), curve


def bootstrap(values, count):
    if len(values)<2:
        return None
    rng = np.random.default_rng(42)
    paths = rng.choice(values, size=(count,len(values))).cumsum(axis=1)
    peaks = np.maximum(0,np.maximum.accumulate(paths,axis=1))
    worst = (peaks-paths).max(axis=1)
    terminal = paths[:,-1]
    bands = np.percentile(paths,[5,50,95],axis=0).round(2)
    return dict(paths=count,seed=42,bands=bands.tolist(),loss_pct=round(float((terminal<0).mean()*100),2),
                drawdown_p95=cash(np.percentile(worst,95)))


def analyze(rows, settings):
    if not rows:
        return None
    for row in rows:
        settle(row,settings)
    risk, curve = drawdown(rows)
    net = [r["net"] for r in rows]
    wins = [v for v in net if v>0]
    losses = [v for v in net if v<0]
    annual = {}
    for year in sorted({r["day"].year for r in rows}):
        group = [r for r in rows if r["day"].year==year]
        dd,_ = drawdown(group)
        months = {}
        for m in sorted({r["day"].month for r in group}):
            months[m] = cash(sum(r["net"] for r in group if r["day"].month==m))
        annual[year] = dict(months=months,total=cash(sum(months.values())),**dd)
    fees = {k:cash(sum(r["fees"][k] for r in rows)) for k in rows[0]["fees"]}
    totals = {k:cash(sum(r[k] for r in rows)) for k in ("buy","sell","charges","gross","slippage","net")}
    return dict(**totals, **risk, fees=fees, orders=sum(r["orders"] for r in rows),
                wins=len(wins),losses=len(losses),flat=len(net)-len(wins)-len(losses),
                win_rate=round(100*len(wins)/len(net),2),expectancy=cash(mean(net)),
                avg_win=cash(mean(wins)) if wins else None,avg_loss=cash(mean(losses)) if losses else None,
                reward_risk=round(mean(wins)/abs(mean(losses)),3) if wins and losses else None,
                best=max(net),worst=min(net),annual=annual,curve=curve,
                monte_carlo=bootstrap(net,settings.paths))
