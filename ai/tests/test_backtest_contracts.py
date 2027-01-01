import json
import unittest
from pathlib import Path
from pydantic import ValidationError
from ai.schemas.backtest_tools import TOOLS, Run, Validate

EXAMPLE = Path(__file__).resolve().parents[2] / "docs/portfolio.example.json"


class Contracts(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXAMPLE.read_text(encoding="utf-8-sig"))
        self.strategy = self.data["strategies"][0]
        self.leg = self.strategy["legs"][0]

    def invalid(self):
        with self.assertRaises(ValidationError):
            Validate(portfolio=self.data)

    def test_example(self):
        Validate(portfolio=self.data)
        self.assertEqual(len(TOOLS), 8)

    def test_limits(self):
        self.leg["on_target"]["count"] = 11
        self.invalid()
        self.leg["on_target"]["count"] = 10
        self.strategy["legs"] = [dict(self.leg, id=f"id{i}") for i in range(10)]
        Validate(portfolio=self.data)
        self.strategy["legs"].append(dict(self.leg,id="extra"))
        self.invalid()

    def test_cycle(self):
        self.strategy["lazy"][0].update(stop=self.leg["stop"],on_stop=self.leg["on_stop"])
        self.invalid()

    def test_reference(self):
        self.leg["on_stop"]["leg_ids"] = ["missing"]
        self.invalid()

    def test_unsupported(self):
        self.data["underlying"] = "SENSEX"
        self.invalid()
        self.data["underlying"] = "NIFTY"
        self.leg["strike"] = {"method":"delta","value":30}
        self.invalid()

    def test_extra_fields(self):
        with self.assertRaises(ValidationError):
            Run(start="2024-01-04",end="2024-01-04",version_id="v1",request_id="r1",
                same_bar="reject",gap_policy="reject",sql="SELECT 1")
