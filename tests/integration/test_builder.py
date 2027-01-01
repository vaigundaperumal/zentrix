from datetime import date, time
from decimal import Decimal
import unittest
import duckdb

from services.backend.backtest import DB, Session, Gap, simulate, days, run, Request
from shared.strategy import Strategy
from services.backend.market_data.fast import indexed


class Builder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(date(2024,1,4))

    def setUp(self):
        self.call = dict(id="L1", side="sell", option="CE", lots=1,
                         strike=dict(method="strike_offset", steps=0))
        self.put = dict(self.call,id="L2",option="PE")

    def replay(self, legs, **extras):
        cfg = Strategy(id="S1",entry="09:35",exit="15:14",legs=legs,**extras)
        result = simulate(self.session,cfg,1)
        fast = indexed([self.session.day],cfg,DB)
        if fast is not None:
            self.assertEqual(simulate(next(fast),cfg,1),result)
        return result

    def test_cached_premium(self):
        self.call.update(strike=dict(method="closest",value=100))
        self.replay([self.call,self.put])

    def test_raw_candles(self):
        result = self.replay([self.call,self.put])
        with duckdb.connect(str(DB),read_only=True) as db:
            value = db.execute("""SELECT sum(if(timestamp='2024-01-04 09:35:00+05:30',open,-open))*65
                FROM option_bars WHERE strike=21600 AND timestamp IN
                ('2024-01-04 09:35:00+05:30','2024-01-04 15:14:00+05:30')""").fetchone()[0]
        self.assertEqual(Decimal(str(result['pnl'])),value)
        self.assertEqual(len(result['trades']),2)

    def test_reverse(self):
        self.call.update(stop=dict(unit="premium_points",value=1),
                         on_stop=dict(mode="asap",reverse=True,count=1,wait_minutes=3))
        first,second = self.replay([self.call])["trades"]
        self.assertEqual(second["side"],"Buy")
        def mins(s):
            h,m = map(int,s.split(":"))
            return h*60+m
        self.assertEqual(mins(second["entry"])-mins(first["exit"]),3)

    def test_lazy(self):
        self.call.update(target=dict(unit="premium_points",value=1),
                         on_target=dict(mode="activate",leg_ids=["L2"]))
        trades = self.replay([self.call],lazy=[self.put])["trades"]
        self.assertEqual([r["leg"] for r in trades],["L1","L2"])
        self.assertLess(trades[0]["exit"],trades[1]["entry"])

    def test_missing(self):
        self.call["strike"]["steps"] = 999
        with self.assertRaises(Gap):
            self.replay([self.call])

    def test_full_expiry_range_against_premium_lists(self):
        dates = days()
        req = Request(start=dates[0],end=dates[-1],portfolio=dict(
            version="1.0",underlying="NIFTY",dte=0,items=[dict(strategy_id="S1")],
            strategies=[dict(id="S1",entry="09:35",exit="15:14",legs=[self.call,self.put])]))
        result = run(req)
        with duckdb.connect(str(DB),read_only=True) as db:
            db.execute("SET enable_progress_bar=false")
            rows = db.execute("""WITH atm AS (
                SELECT trading_date, CAST(floor((open+25)/50)*50 AS INTEGER) k
                FROM bt_spot_0 WHERE (timestamp AT TIME ZONE 'Asia/Kolkata')::TIME='09:35')
                SELECT trading_date,k,(timestamp AT TIME ZONE 'Asia/Kolkata')::TIME tm,
                    list_filter(premium_call, lambda x: x.strike=k AND NOT x.is_filled)[1].open,
                    list_filter(premium_put, lambda x: x.strike=k AND NOT x.is_filled)[1].open,
                    s.is_filled
                FROM bt_premiums_0 JOIN atm USING(trading_date)
                JOIN bt_spot_0 s USING(trading_date,timestamp)
                WHERE tm BETWEEN '09:35' AND '15:14' ORDER BY trading_date,tm""").fetchall()
        by_day = {}
        gaps = set()
        for day,k,t,ce,pe,filled in rows:
            by_day.setdefault(day,[]).append((k,ce,pe))
            if ce is None or pe is None or filled:
                gaps.add(day)
        self.assertEqual(gaps,{x["day"] for x in result["skipped"]})
        self.assertEqual(set(dates)-gaps,{x["day"] for x in result["results"]})
        for x in result["results"]:
            bars = by_day[x["day"]]
            self.assertEqual(len(x["trades"]),2)
            for i,tr in enumerate(x["trades"],1):
                self.assertEqual(tr["contract"],f"{bars[0][0]} {('CE','PE')[i-1]}")
                self.assertEqual(tr["entry_price"],float(bars[0][i]))
                self.assertEqual(tr["exit_price"],float(bars[-1][i]))
                self.assertEqual(tr["pnl"],float((bars[0][i]-bars[-1][i])*65))

    def test_complete(self):
        self.call.update(stop=dict(unit="premium_points",value=1))
        trades = self.replay([self.call,self.put],square_off="complete")["trades"]
        self.assertEqual(trades[0]["exit"],trades[1]["exit"])
        self.assertEqual(trades[1]["reason"],"Square off")
