import json
import unittest
from pathlib import Path
from unittest.mock import patch

from ai.agents.timed import generate
from ai.agents.direct import Draft
from ai.evaluation.strategy_examples import request
from services.backend.backtest import Request, run

CASES = json.loads((Path(__file__).parents[1]/"evaluation/timed_cases.json").read_text())
PROMPT = "Write a single lot ATM call at 09:45, risk 18% as stop loss and wind up at 15:10."


class Timed(unittest.TestCase):
    def test_reference_contracts(self):
        for i,case in enumerate(CASES,1):
            with self.subTest(case=i):
                expected=Request.model_validate(case["expected"])
                base=request().model_copy(update=dict(start=expected.start,end=expected.end))
                self.assertEqual(generate(None,base,case["prompt"],True,False),expected)

    @patch("ai.agents.timed.local_model.remote",return_value=True)
    @patch("ai.agents.timed.local_model.structured")
    def test_remote(self,model,peer):
        def sample(**changes):
            leg=dict(side="sell",option="CE",lots=1,strike="ATM",sl="18%",target=None)
            leg.update(changes)
            return Draft(sets=[dict(entry="09:45",exit="15:10",legs=[leg])])
        model.return_value=sample()
        draft=generate(None,request(),PROMPT,True,True)
        self.assertEqual(draft.portfolio.strategies[0].legs[0].stop.value,18)
        for bad in [sample(target="100%"),sample(option="PE"),sample(sl="18pt")]:
            model.return_value=bad
            with self.assertRaises(ValueError):
                generate(None,request(),PROMPT,True,True)

    def test_unfamiliar_offline(self):
        with self.assertRaises(ValueError):
            generate(None,request(),PROMPT,True,False)


if __name__=="__main__":
    # Run explicitly against the local market-data snapshot.
    for i,case in enumerate(CASES,1):
        report=run(Request.model_validate(case["expected"]))
        days=report["results"]
        assert len(days)==case["sessions"],i
        assert sum(len(d["trades"]) for d in days)==case["trades"],i
        hits=0
        for d in days:
            trades=d["trades"]
            stops=[t["exit"] for t in trades if t["reason"]=="Portfolio stop"]
            if stops:
                hits+=1
                assert all(t["exit"]<=min(stops) and t["entry"]<min(stops) for t in trades)
            if i==5:
                for leg in ("L1","L2"):
                    fills=[t for t in trades if t["leg"]==leg]
                    assert len(fills)<=3
                    for t in fills[1:]:
                        assert t["entry"]<"13:30" and t["contract"]==fills[0]["contract"]
                        assert t["entry_price"]<=fills[0]["entry_price"]
        print(i,len(days),hits)
        if i==10: assert hits
