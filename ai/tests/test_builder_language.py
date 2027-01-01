import unittest
from ai.evaluation.strategy_examples import examples,request
from ai.agents.strategy import propose
from ai.optimization.jobs import combinations
from services.backend.backtest import run
from fastapi import HTTPException


class BuilderLanguage(unittest.TestCase):
    def test_natural_straddle_window(self):
        prompt = "Backtest a Nifty ATM short straddle. Sell 1 lot of ATM CE and ATM PE at 9:20 AM. Apply a 25% stop-loss to each leg independently. Exit all remaining positions at 3:15 PM. Trade only on expiry days. Backtest from January 2024 to December 2025."
        result = propose(request(),prompt,True,True)
        cfg = result.portfolio.strategies[0]
        self.assertEqual((cfg.entry,cfg.exit,cfg.square_off),("09:20","15:15","partial"))
        self.assertEqual((str(result.start),str(result.end)),("2024-01-04","2025-12-30"))
        self.assertEqual([(l.option,l.side,l.lots,l.strike.steps,l.stop.unit,l.stop.value)
                          for l in cfg.legs],[(side,"sell",1,0,"premium_pct",25) for side in ("CE","PE")])
        with self.assertRaisesRegex(ValueError,"single value for entry"):
            propose(request(),prompt+" Entry 10:00.",True,True)

    def test_all_labels(self):
        for prompt,expected in examples():
            with self.subTest(prompt=prompt):
                self.assertEqual(propose(request(),prompt,True,True),expected)

    def test_replay(self):
        for prompt,expected in examples():
            if not any(x in prompt for x in ("A1:", "RE-ASAP twice", "RBO high", "spot momentum up", "overall SL")):
                continue
            with self.subTest(prompt=prompt):
                actual=run(propose(request(),prompt,True,True))
                self.assertEqual(actual["results"],run(expected)["results"])
                self.assertTrue(actual["results"])

    def test_grid(self):
        grid={"entry":["09:30","09:45"],"L1.strike":[dict(method="strike_offset",steps=k) for k in (0,1,-1)],
              "L1.side":["buy","sell"],"settings.brokerage":[0,20]}
        rows=combinations(request(),grid)
        self.assertEqual(len(rows),24)
        self.assertEqual(rows[-1]["request"]["settings"]["brokerage"],20)

    def test_reject(self):
        for text in ["sell ATM CE on SL RE-ASAP 2","buy ATM CE momentum up 10% RBO high until 10:00",
                     "sell ATM CE SL 20% on SL re-asap 11","L1: sell ATM CE SL 10% on SL activate A9",
                     "short straddle overall trail 10 every 20","sell ATM CE SL 10% on sl re-asap",
                     "sell ATM CE target 20% on target at cost 3 reverse unexpected"]:
            with self.subTest(prompt=text),self.assertRaises((ValueError,HTTPException)):
                propose(request(),text,True,True)

    def test_nearby_examples(self):
        from ai.agents.examples import suggest
        for query,feature in [("lazy leg","activate"),("spot range breakout high","RBO high"),
                              ("re-asap reverse","reverse RE-ASAP"),("momentum down","momentum down")]:
            self.assertIn(feature,suggest(query))
        self.assertIsNone(suggest("unrelated"))

    def test_end_time_on_final_leg(self):
        cfg=propose(request(),"L1: sell ATM CE L2: buy OTM2 PE exit 14:45",True,True)
        self.assertEqual(cfg.portfolio.strategies[0].exit,"14:45")

    def test_punctuated_basket_and_lazy_prompt(self):
        from ai.evaluation.strategy_examples import leg, risk
        prompt="Entry 09:30 exit 15:15 overall SL 2000 overall target 4000. L1: Sell ATM CE SL 20% on SL reverse RE-ASAP twice wait 3 minutes. L2: Sell ATM PE target 30% on target activate A1. A1: Buy OTM1 CE momentum up 5%."
        expected=request([
            leg(stop=risk(20),on_stop=dict(mode="asap",reverse=True,count=2,wait_minutes=3)),
            leg(option="PE",identifier="L2",target=risk(30),on_target=dict(mode="activate",leg_ids=["A1"]))],
            lazy=[leg("buy","CE","A1",1,momentum=dict(direction="up",**risk(5)))],
            basket=dict(stop=risk(2000,"inr"),target=risk(4000,"inr")))
        for sep in (" ", "\n", "\\\n", "\\\r\n"):
            with self.subTest(sep=sep):
                text=prompt.replace(". ","."+sep)
                self.assertEqual(propose(request(),text,True,True),expected)
        decimal=propose(request(),prompt.replace("4000.","4000.50."),True,True)
        self.assertEqual(decimal.portfolio.strategies[0].basket.target.value,4000.5)
        with self.assertRaises(ValueError):
            propose(request(),prompt.replace("4000.","4000.50%."),True,True)
