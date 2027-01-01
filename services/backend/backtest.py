"""Intraday simulation. All decisions and fills use observed one-minute opens."""
from datetime import time
from decimal import Decimal as D
from functools import lru_cache
from pathlib import Path

import duckdb
from fastapi import FastAPI, HTTPException, Body
from fastapi.staticfiles import StaticFiles

from shared.strategy import Portfolio, Window
from services.backend.performance import Assumptions, analyze
from services.backend.market_data.session import DB, Session, offset_sessions
from services.backend.market_data.fast import indexed

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    from ai.api.accounts import install
    install()
    from services.backend.paper_algo import start_worker
    shutdown=start_worker()
    manual_paper.start(shutdown)
    try:
        yield
    finally:
        shutdown.set()

app = FastAPI(title="Zentrix AI",lifespan=lifespan)
ZERO = D(0)


class Request(Window):
    portfolio: Portfolio
    settings: Assumptions = Assumptions()


class Gap(Exception):
    pass


def number(x):
    return D(str(x))


def minute(t):
    return t.hour * 60 + t.minute


def distance(rule, base):
    return number(rule.value) * (base / 100 if rule.unit.endswith("pct") else 1)


def strike(s, t, leg):
    spec, side = leg.strike, leg.option
    method = spec.method
    if method in ("strike_offset", "straddle_width", "atm_pct"):
        atm = s.atm(t)
        if atm is None:
            raise Gap("Missing spot at selection")
        if method == "strike_offset":
            return atm + spec.steps * (50 if side == "CE" else -50)
        width = s.straddle_open(t, atm) if method == "straddle_width" else D(atm) / 100
        if width is None:
            raise Gap("Missing ATM pair")
        return int((atm + width * number(spec.signed_factor) + 25) // 50) * 50
    chain = s.opening_chain(t, side)
    if method == "closest":
        match = s.nearest(t, side, spec.value)
    else:
        low = number(spec.low if method == "premium_range" else spec.value if method == "at_least" else 0)
        high = number(spec.high if method == "premium_range" else spec.value if method == "at_most" else "Infinity")
        highest = method == "at_most" or getattr(spec, "pick", "") == "highest"
        match = min(((p,k) for p,k in chain if low <= p <= high),
                    key=lambda x: (-x[0] if highest else x[0], x[1]), default=None)
    if match is None:
        raise Gap("No matching premium")
    return match[1]


def simulate(s, cfg, multiplier, slip=ZERO):
    worker = _steps(s,cfg,multiplier,slip,False)
    try:
        next(worker)
    except StopIteration as done:
        return done.value
    raise RuntimeError("Unexpected portfolio checkpoint")


def _steps(s,cfg,multiplier,slip,monitor):
    start, end = map(time.fromisoformat, (cfg.entry, cfg.exit))
    todo = {l.id: dict(leg=l, due=minute(start), side=l.side, mode="repeat_entry") for l in cfg.legs}
    lazy = {l.id:l for l in cfg.lazy}
    live, retries, trades = {}, {}, []
    realized = ZERO
    peak = ZERO
    basket = cfg.basket
    floor = -number(basket.stop.value) if basket.stop else None
    timed = (not monitor and hasattr(s,"clock") and not any((basket.stop,basket.target,basket.trail,basket.profit_lock))
             and not any(l.stop or l.target or l.trail or l.momentum or l.breakout for l in cfg.legs))
    for t in (s.clock(start,end,live) if timed else s.spot):
        if not start <= t <= end:
            continue
        stamp = t.strftime("%H:%M")
        spot = s.spot[t]
        if cfg.cancel_at and stamp >= cfg.cancel_at:
            todo={k:task for k,task in todo.items() if task.get("retry")}
            if not live and not todo:
                break
        if spot.filled and (live or todo):
            raise Gap(f"{stamp} missing spot")
        halt = False
        if monitor:
            # Mark before accepting entries, including retries due on this minute.
            mark = realized
            for pos in live.values():
                bar = s.completed(t,pos["leg"].option,pos["k"])
                if not bar:
                    raise Gap(f"{stamp} missing portfolio quote")
                mark += (bar.open-pos["entry"])*pos["sign"]*pos["qty"]
            halt = yield t,mark
            if halt:
                todo.clear()
        for ident, task in list(todo.items()):
            if t == end or minute(t) < task["due"]:
                continue
            if task.get("retry") and cfg.no_reentry_after and stamp > cfg.no_reentry_after:
                del todo[ident]
                continue
            leg = task["leg"]
            if "strike" not in task:
                task["strike"] = strike(s,t,leg)
                task["since"] = t
            k = task["strike"]
            bar = s.completed(t,leg.option,k)
            if not bar:
                raise Gap(f"{stamp} missing {k} {leg.option}")
            price = bar.open
            if task["mode"] == "at_cost":
                if (price - task["cost"]) * task["approach"] < 0:
                    continue
            if task["mode"] == "repeat_entry":
                m = leg.momentum
                if m:
                    value = spot.open if m.unit.startswith("underlying") else price
                    base = task.setdefault("base",value)
                    if (value-base)*(1 if m.direction=="up" else -1) < distance(m,base):
                        continue
                b = leg.breakout
                if b:
                    until = time.fromisoformat(b.until)
                    if t < until:
                        continue
                    if task["since"] >= until:
                        raise Gap("Breakout window expired")
                    if "edge" not in task:
                        bars = [s.spot[u] if b.source=="underlying" else s.completed(u,leg.option,k)
                                for u in s.spot if task["since"] <= u < until]
                        if any(not v or v.filled for v in bars):
                            raise Gap("Incomplete breakout range")
                        task["edge"] = max(v.high for v in bars) if b.edge=="high" else min(v.low for v in bars)
                    value = spot.open if b.source=="underlying" else price
                    if (value-task["edge"])*(1 if b.edge=="high" else -1) <= 0:
                        continue
            fill = price * (1 + slip if task["side"]=="buy" else 1 - slip)
            live[ident] = dict(leg=leg,k=k,original=task.get("cost",fill),entry=fill,raw=price,spot=spot.open,at=stamp,
                               sign=1 if task["side"]=="buy" else -1,
                               qty=s.quantity(leg.lots*multiplier), floor=None)
            del todo[ident]

        reasons = {}
        total = realized
        for ident,pos in live.items():
            l = pos["leg"]
            bar = s.completed(t,l.option,pos["k"])
            if not bar:
                raise Gap(f"{stamp} missing {pos['k']} {l.option}")
            pos["price"] = bar.open
            move = (bar.open-pos["entry"])*pos["sign"]
            total += move*pos["qty"]
            if t == end:
                reasons[ident] = "Time"
                continue
            if cfg.stop_monitoring_after and stamp > cfg.stop_monitoring_after:
                continue
            if l.trail:
                factor = pos["entry"]/100 if l.trail.unit=="premium_pct" else D(1)
                if not factor:
                    raise Gap("Zero premium for trail")
                steps = max(ZERO, move // (number(l.trail.every)*factor))
                level = steps*number(l.trail.move_stop)*factor-distance(l.stop,pos["entry"])
                pos["floor"] = level if pos["floor"] is None else max(pos["floor"],level)
            for reason, rule in (("Stop",l.stop),("Target",l.target)):
                if not rule:
                    continue
                underlying = rule.unit.startswith("underlying")
                change = ((spot.open-pos["spot"])*pos["sign"]*(1 if l.option=="CE" else -1)
                          if underlying else move)
                limit = distance(rule,pos["spot"] if underlying else pos["entry"])
                if (change <= -limit if reason=="Stop" else change >= limit):
                    reasons[ident] = reason
                    break
            if pos["floor"] is not None and move <= pos["floor"]:
                reasons[ident] = "Stop"

        peak = max(peak,total)
        lock, trail = basket.profit_lock, basket.trail
        if lock and peak >= number(lock.trigger_inr):
            level = number(lock.lock_inr)
            if trail:
                level += ((peak-number(lock.trigger_inr)) // number(trail.every_inr))*number(trail.move_stop_inr)
            floor = max(floor,level) if floor is not None else level
        elif trail and not lock:
            floor = -number(basket.stop.value)+(peak // number(trail.every_inr))*number(trail.move_stop_inr)
        forced = None
        if floor is not None and total <= floor:
            forced = "MTM trail" if not basket.stop or floor > -number(basket.stop.value) else "Basket stop"
        elif basket.target and total >= number(basket.target.value):
            forced = "Basket target"
        if halt:
            forced = "Portfolio stop"
        if not forced and cfg.breakeven!="off" and "Stop" in reasons.values():
            for ident,p in live.items():
                if ident not in reasons and (cfg.breakeven=="all" or p["leg"].stop):
                    p["floor"] = max(ZERO,p["floor"] or ZERO)
                    if (p["price"]-p["entry"])*p["sign"] <= ZERO:
                        reasons[ident] = "Stop"
        if forced or (reasons and cfg.square_off=="complete"):
            reasons = {i: forced or reasons.get(i,"Square off") for i in live}
            todo.clear()
        for ident, reason in reasons.items():
            pos = live.pop(ident)
            l = pos["leg"]
            exit_fill = pos["price"]*(1-slip*pos["sign"])
            pnl = (exit_fill-pos["entry"])*pos["qty"]*pos["sign"]
            realized += pnl
            trades.append(dict(day=s.day,leg=ident,side="Buy" if pos["sign"]==1 else "Sell",
                               contract=f"{pos['k']} {l.option}",units=pos["qty"],entry=pos["at"],
                               entry_price=float(pos["entry"]),exit=stamp,exit_price=float(exit_fill),
                               slippage=float((pos["raw"]+pos["price"])*pos["qty"]*slip),
                               reason=reason,pnl=float(pnl)))
            action = l.on_stop if reason=="Stop" else l.on_target if reason=="Target" else None
            if not action or forced or t == end:
                continue
            due = minute(t)+max(1,action.wait_minutes)
            if cfg.no_reentry_after and due > minute(time.fromisoformat(cfg.no_reentry_after)):
                continue
            if action.mode=="activate":
                for ref in action.leg_ids:
                    if ref not in live and ref not in todo:
                        todo[ref] = dict(leg=lazy[ref],due=due,side=lazy[ref].side,mode="repeat_entry",retry=True)
            else:
                key = ident,reason
                if retries.get(key,0) >= action.count:
                    continue
                retries[key] = retries.get(key,0)+1
                buy = (pos["sign"]==1) != action.reverse
                task = dict(leg=l,due=due,side="buy" if buy else "sell",mode=action.mode,retry=True)
                if action.mode=="at_cost":
                    task.update(strike=pos["k"],cost=pos["original"],
                                approach=pos["sign"] if reason=="Stop" else -pos["sign"])
                todo[ident] = task
        if forced:
            break
        if not live and not todo:
            break
    if hasattr(s,"capture"):
        s.capture(cfg.id,live,todo)
    elif live:
        raise Gap("Exit unavailable")
    return dict(day=s.day,pnl=float(realized),trades=trades)


@app.get("/api/days")
def days():
    return list(_days(DB, DB.stat().st_mtime_ns))


@lru_cache(maxsize=1)
def _days(db, revision):
    with duckdb.connect(str(db),read_only=True) as con:
        return [r[0] for r in con.execute("SELECT DISTINCT trading_date FROM bt_spot_0 ORDER BY 1").fetchall()]


@lru_cache(maxsize=3)
def session(day, revision):
    return Session(day)


def active_sets(req):
    p=req.portfolio
    lookup={c.id:c for c in p.strategies}
    pairs=[(lookup[it.strategy_id],it) for it in p.items if it.enabled]
    if not 1 <= len(pairs) <= 10 or len({c.id for c,it in pairs})!=len(pairs):
        raise HTTPException(422,"Select 1 to 10 distinct enabled sets")
    enabled={c.id:c for c,it in pairs}
    for cfg,item in pairs:
        if cfg.positive_set and (cfg.positive_set not in enabled or enabled[cfg.positive_set].entry>=cfg.entry):
            raise HTTPException(422,"The referenced set must be enabled and start earlier.")
        _check(cfg,item)
    return pairs


def validate_execution(req):
    return active_sets(req)[0]


def _check(cfg,item):
    b = cfg.basket
    if b.trail and not (b.stop or b.profit_lock):
        raise HTTPException(422,"Set a strategy stop or a profit lock before enabling trailing.")
    if b.profit_lock and b.profit_lock.lock_inr >= b.profit_lock.trigger_inr:
        raise HTTPException(422,"Locked profit must be below its activation threshold.")
    if b.trail and b.trail.move_stop_inr > b.trail.every_inr:
        raise HTTPException(422,"Trail increment cannot exceed the profit step.")
    if (b.momentum or b.on_stop or b.on_target
            or any(r and r.unit!="inr" for r in (b.stop,b.target))):
        raise HTTPException(422,"Only rupee basket stops and targets are supported")
    for l in cfg.legs+cfg.lazy:
        if (getattr(l.strike,"reference","spot")!="spot" or (l.trail and l.stop.unit.startswith("underlying"))
                or (l.momentum and l.breakout)):
            raise HTTPException(422,"Use spot strikes, premium stops for trailing, and one entry condition per leg")
    return cfg, item


def run(req: Request):
    return execute(req)


def portfolio_day(s,pairs,slip,limit):
    pending={}
    gates={c.id:c.positive_set for c,_ in pairs if c.positive_set}
    settled={}
    closed=ZERO
    trades=[]
    def advance(key,worker,halt):
        nonlocal closed
        try:
            t,value=worker.send(halt)
            pending[key]=(t,value,worker)
        except StopIteration as done:
            settled[key]=number(done.value["pnl"])
            for trade in done.value["trades"]:
                trades.append(dict(trade,leg=key+"."+trade["leg"]))
                closed += number(trade["pnl"])
    for cfg,it in pairs:
        advance(cfg.id,_steps(s,cfg,it.multiplier,slip,True),None)
    while pending:
        now=min(t for t,_,_ in pending.values())
        marks={k:v for k,(t,v,_) in pending.items() if t==now}
        total=closed+sum(marks.values())
        snapshot={**settled,**marks}
        hit=limit is not None and total <= -number(limit)
        for key,(t,v,worker) in list(pending.items()):
            if t==now:
                del pending[key]
                source=gates.pop(key,None)
                if source and snapshot.get(source,ZERO)<=ZERO:
                    worker.close()
                    continue
                advance(key,worker,hit)
        if hit:
            break
    trades.sort(key=lambda x:x["exit"])
    return dict(day=s.day,pnl=float(closed),trades=trades)


def execute(req, cancelled=None):
    pairs=active_sets(req)
    cfg,item=pairs[0]
    grouped=len(pairs)>1 or req.portfolio.stop_inr is not None
    if grouped:
        cfg=next((c for c,_ in pairs if any(l.breakout for l in c.legs+c.lazy)),cfg)
    results, skipped = [], []
    selected = [d for d in days() if req.start <= d <= req.end
                and any(not it.weekdays or d.strftime("%a") in it.weekdays for _,it in pairs)]
    sessions = indexed(selected,cfg,DB)
    if sessions is None:
        if not grouped and all(l.strike.method == "strike_offset" for l in cfg.legs + cfg.lazy):
            sessions = offset_sessions(selected, cfg)
        else:
            sessions = (session(d,DB.stat().st_mtime_ns) for d in selected)
    for s in sessions:
        if cancelled and cancelled():
            raise InterruptedError('Cancelled')
        try:
            slip=number(req.settings.slippage_pct)/100
            if grouped:
                today=[(c,it) for c,it in pairs if not it.weekdays or s.day.strftime("%a") in it.weekdays]
                results.append(portfolio_day(s,today,slip,req.portfolio.stop_inr))
            else:
                results.append(simulate(s,cfg,item.multiplier,slip))
        except Gap as e:
            skipped.append(dict(day=s.day,reason=str(e)))
    report = analyze(results,req.settings)
    return dict(results=results,skipped=skipped,report=report,settings=req.settings)


from ai.api import accounts
from fastapi import Request as WebRequest
from fastapi.responses import HTMLResponse

app.include_router(accounts.router)
app.middleware("http")(accounts.guard)



@app.get("/strategy.html")
def workspace(request:WebRequest):
    page=(Path(__file__).resolve().parents[2]/"frontend/builder/strategy.html").read_text("utf8")
    return HTMLResponse(page.replace("<head>",'<head><meta name="workspace" content="'+request.state.user[0]+'">'))


@app.post("/api/backtest")
def browser_run(req:Request,request:WebRequest):
    from ai.optimization.jobs import record_run
    from ai.guardrails.policy import validate
    result=run(validate(req))
    result["run_id"]=record_run(request.state.user[0],req,result)
    return result


from ai.api.router import router as ai_router
app.include_router(ai_router)
from services.backend.analytics import router as market_router
app.include_router(market_router)
from services.backend.paper_algo import router as paper_router
app.include_router(paper_router)
from services.backend import manual_paper
app.include_router(manual_paper.router)


@app.post('/api/draft')
def local_draft(request: Request, message: str = Body(max_length=1200),
                create: bool = Body(True),
                defaults: bool = Body(False)):
    from ai.agents.strategy import propose
    try:
        from ai.agents.timed import generate
        proposal = generate(None,request,message,defaults,False) if create else propose(request,message,False)
        validate_execution(proposal)
        return proposal
    except ValueError as exc:
        raise HTTPException(422,str(exc)[:240]) from None


app.mount("/",StaticFiles(directory=Path(__file__).resolve().parents[2]/"frontend/builder",html=True))
