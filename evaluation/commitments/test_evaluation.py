import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluator import match_commitments, metrics, owner_norm


class EvaluationTests(unittest.TestCase):
    def test_exact_and_wrong_owner(self):
        expected = [{"owner": "Sara", "owners": ["Sara"], "promise": "send Northwind report"}]
        exact = match_commitments(expected, [{"owner": "Sara", "promise": "send the Northwind report"}], "G01")
        self.assertEqual(exact["true_positives"], 1)
        wrong = match_commitments(expected, [{"owner": "Devon", "promise": "send the Northwind report"}], "G01")
        self.assertEqual(wrong["true_positives"], 0)
        self.assertEqual(wrong["false_positives"], 1)
        self.assertEqual(wrong["owner_mismatches"], 1)

    def test_precision_recall_f1(self):
        counts = {"true_positives": 2, "false_positives": 1, "false_negatives": 1,
                  "promise_matches": 2, "owner_matches": 2, "owner_mismatches": 0, "missing_owners": 0}
        m = metrics(counts)
        self.assertAlmostEqual(m["precision"], 2 / 3)
        self.assertAlmostEqual(m["recall"], 2 / 3)
        self.assertAlmostEqual(m["f1"], 2 / 3)

    def test_owner_alias_team(self):
        self.assertEqual(owner_norm("We"), "team")


if __name__ == "__main__":
    unittest.main()
