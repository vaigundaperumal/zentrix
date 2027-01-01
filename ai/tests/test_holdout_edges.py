"""Controlled open-price checks. Run via python -m ai.tests.test_holdout_edges."""
import unittest
from datetime import date,time
from decimal import Decimal as D
from services.backend.market_data.session import Session,Bar
from services.backend.backtest import simulate,portfolio_day,Gap
from shared.strategy import Strategy,Item


def tape(calls,puts=None,spots=None):
    s=Session.__new__(Session)
    s.day=date(2024,1,4)
    s.spot,s.bars={},{}
    for j,ce in enumerate(calls):
        t=time(9,20+j)
        def bar(v):
            return Bar(D(v),D(v+60),D(v-60),D(v),0,None,t,False)
        s.spot[t]=bar(spots[j] if spots else 22000)
        if ce is not None:s.bars[t,"CE",22000]=bar(ce)
        if puts:s.bars[t,"PE",22000]=bar(puts[j])
    return s


def cfg(side="sell",pair=False,**fields):
    legs=[dict(id="L"+str(i),side=side,option=o,lots=1,
               strike=dict(method="strike_offset",steps=0),
               stop=dict(unit="premium_pct",value=20),
               target=dict(unit="premium_pct",value=40))
          for i,o in enumerate(["CE","PE"] if pair else ["CE"],1)]
    return Strategy(id="S1",entry="09:20",exit="09:24",legs=legs,**fields)


class EdgeTests(unittest.TestCase):
    def test_pending_cutoff(self):
        from shared.strategy import Momentum
        c=cfg(cancel_at="09:22")
        c.legs[0].momentum=Momentum(direction="down",unit="premium_pct",value=10)
        for price,count in [(100,0),(90,1)]:
            out=simulate(tape([100,price,85,80,85]),c,1)
            self.assertEqual(len(out["trades"]),count)

    def test_gate_uses_current_mark_or_realized_value(self):
        for price,expected in [(90,True),(100,False),(110,False),(60,True),(120,False)]:
            s=tape([100,price,price,100,100])
            first=cfg()
            second=cfg(positive_set="S1").model_copy(update=dict(id="S2",entry="09:22"))
            out=portfolio_day(s,[(c,Item(strategy_id=c.id)) for c in (first,second)],D(0),None)
            self.assertEqual(any(t["leg"].startswith("S2.") for t in out["trades"]),expected)

    def test_buy_sell(self):
        for side,x,reason,pnl in [("buy",80,"Stop",-1300),("buy",140,"Target",2600),
                                  ("sell",120,"Stop",-1300),("sell",60,"Target",2600)]:
            out=simulate(tape([100,x]),cfg(side),1)
            self.assertEqual((out["trades"][0]["reason"],out["pnl"]),(reason,pnl))

    def test_cross_both_levels_intrabar(self):
        # All bars have high 160 and low 40, open 100.
        out=simulate(tape([100]*5),cfg(),1)
        self.assertEqual(out["trades"][0]["reason"],"Time")

    def test_missing_and_copied(self):
        s=tape([None,100,100,100,100])
        with self.assertRaises(Gap):simulate(s,cfg(),1)
        s.bars[time(9,20),"CE",22000]=s.bars[time(9,21),"CE",22000]._replace(filled=True)
        with self.assertRaises(Gap):simulate(s,cfg(),1)

    def test_future_spot(self):
        for future in (21000,23000):
            out=simulate(tape([100,120],spots=[22005,future]),cfg(),1)
            self.assertEqual(out["trades"][0]["contract"],"22000 CE")

    def test_daily_reset(self):
        c=cfg()
        from shared.strategy import Retry
        c.legs[0].on_stop=Retry(mode="asap",count=1)
        for day in (4,11):
            s=tape([100,120,100,120,100])
            s.day=date(2024,1,day)
            out=simulate(s,c,1)
            self.assertEqual([v["entry"] for v in out["trades"]],["09:20","09:22"])

    def test_combined_mtm_and_cancellation(self):
        # At 09:22 realized -1300 plus floating -780 breaches -2000.
        s=tape([100,120,120,100,100],[100,100,112,100,100])
        for start in ("09:22","09:23"):
            sets=[cfg(pair=True),cfg().model_copy(update=dict(id="S2",entry=start))]
            out=portfolio_day(s,[(c,Item(strategy_id=c.id)) for c in sets],D(0),2000)
            self.assertEqual(out["pnl"],-2080)
            self.assertEqual([(v["leg"],v["reason"]) for v in out["trades"]],
                             [("S1.L1","Stop"),("S1.L2","Portfolio stop")])

    def test_profit_lock_steps(self):
        c=cfg(pair=True,basket=dict(stop=dict(unit="inr",value=4000),
            profit_lock=dict(trigger_inr=3000,lock_inr=1500),
            trail=dict(every_inr=1000,move_stop_inr=500)))
        # Peak 4160 -> floor 2000. The next observed open gives 1950.
        out=simulate(tape([100,68,85],[100,68,85]),c,1)
        self.assertEqual(out["pnl"],1950)
        self.assertEqual([x["reason"] for x in out["trades"]],["MTM trail"]*2)


if __name__=="__main__":
    unittest.main()
