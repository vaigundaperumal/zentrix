import unittest
from ai.tests.test_workspace import base
from ai.agents.strategy import propose
from ai.optimization.jobs import combinations


class Prompts(unittest.TestCase):
    def test_simple(self):
        for msg in ["sell atm straddle", "I want to sell 1 lot ATM CE and PE",
                    "sell nifty at the money straddle"]:
            cfg=propose(base(),msg,True,True).portfolio.strategies[0]
            self.assertEqual((cfg.entry,cfg.exit),("09:30","15:15"))
            self.assertEqual([l.option for l in cfg.legs],["CE","PE"])

    def test_scope(self):
        req=propose(base(),"short straddle CE SL 15% PE SL 20%",True,True)
        self.assertEqual([l.stop.value for l in req.portfolio.strategies[0].legs],[15,20])
        grid={"L1.stop":[dict(unit="premium_pct",value=x) for x in (10,20,30)],
              "L2.target":[dict(unit="premium_points",value=x) for x in (5,10)]}
        items=combinations(req,grid)
        self.assertEqual(len(items),6)
        a,b=items[-1]["request"]["portfolio"]["strategies"][0]["legs"]
        self.assertEqual((a["stop"]["value"],b["target"]["value"],b["stop"]["value"]),(30,10,20))

    def test_risk_order(self):
        for risk in ["20% SL 40% target","sl 20% target 40%","20 percent stoploss and tgt 40%"]:
            cfg=propose(base(),"short straddle 09:45-15:05 "+risk,True,True).portfolio.strategies[0]
            self.assertEqual((cfg.entry,cfg.exit),("09:45","15:05"))
            self.assertEqual((cfg.legs[0].stop.value,cfg.legs[0].target.value),(20,40))

    def test_call(self):
        cfg=propose(base(),"Buy two lots ATM call at 10:05 am, exit at 2:30 pm SL 12 pts",True)
        s=cfg.portfolio.strategies[0]
        self.assertEqual((s.entry,s.exit,s.legs[0].lots,s.legs[0].stop.unit),("10:05","14:30",2,"premium_points"))

    def test_missing_units(self):
        with self.assertRaisesRegex(ValueError,"risk unit"):
            propose(base(),"sell atm straddle with 20 sl",True,True)

    def test_all_dates(self):
        from services.backend.backtest import days
        req=propose(base(),"run sell ATM straddle for all available expiries",True,True)
        self.assertEqual((req.start,req.end),(days()[0],days()[-1]))
