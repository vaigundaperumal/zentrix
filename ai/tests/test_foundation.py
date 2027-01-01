import json
import unittest
from ai.evaluation.benchmark import DATA, Answer, portfolio, score
from ai.llm.ollama_client import MODEL_NAME


class Foundation(unittest.TestCase):
    def setUp(self):
        self.expected = json.loads(DATA.read_text().splitlines()[0])["expected"]
        self.fields = dict(zip(["side","option","lots","entry","exit","sl","target"], self.expected))
        self.fields["abstain"] = False

    def test_straddle(self):
        self.assertTrue(score(json.dumps(self.fields), self.expected)["correct"])
        legs = portfolio(Answer(**self.fields)).strategies[0].legs
        self.assertEqual([l.option for l in legs], ["CE", "PE"])
        self.assertEqual(legs[1].stop.unit, "premium_pct")

    def test_semantic_mismatch(self):
        outcome = score(json.dumps(dict(self.fields, sl=10)), self.expected)
        self.assertTrue(outcome["portfolio_ok"])
        self.assertFalse(outcome["correct"])

    def test_bad_time(self):
        outcome = score(json.dumps(dict(self.fields, exit="09:20")), self.expected)
        self.assertFalse(outcome["portfolio_ok"])

    def test_fail_closed(self):
        for raw in ["invalid", "{}", '{"abstain":false}', '{"abstain":true,"sql":"select"}']:
            self.assertFalse(score(raw, None)["correct"])
        self.assertTrue(score('{"abstain":true}', None)["correct"])
        self.assertFalse(score('{"abstain":true}', self.expected)["correct"])
