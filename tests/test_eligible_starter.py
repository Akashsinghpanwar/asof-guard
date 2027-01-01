"""Test the copyable SQLite policy example against independently authored cases."""
import unittest
from asof_guard import Corpus, grade_context_suite
from examples.eligible_starter.run_capture import REFERENCE, CASES, capture

class TestEligibleStarter(unittest.TestCase):
    def test_same_answers_different_context(self):
        corpus = Corpus.from_json(REFERENCE)
        baseline = None
        capture_ids = set()
        for mode, known, eligible in (("clean", 6, 6), ("stale", 6, 1), ("future", 1, 0)):
            with self.subTest(mode=mode):
                plan, obs, ctx = capture(mode)
                expected = {(day, cutoff): (value, source) for day, cutoff, value, source in CASES}
                for row in obs["observations"]:
                    query, response = row["query"], row["response"]
                    value, source = expected[(query["effective_on"], query["known_on"])]
                    self.assertEqual(response["status"], "answer" if source else "abstain")
                    self.assertEqual(response.get("value"), value)
                    self.assertEqual(response["source_ids"], [source] if source else [])
                if baseline is None:
                    baseline = obs["observations"]
                self.assertEqual(obs["observations"], baseline)
                self.assertEqual(obs["capture_id"], ctx["capture_id"])
                self.assertNotIn(obs["capture_id"], capture_ids)
                capture_ids.add(obs["capture_id"])
                self.assertTrue(all("currency-note" in r["source_ids"] for r in ctx["contexts"]))
                for opt, passes in (("require_known_context", known), ("require_eligible_fact_context", eligible)):
                    report = grade_context_suite(corpus, obs, ctx, query_plan=plan,
                                                 require_capture_id=True, **{opt: True})
                    self.assertEqual(report["summary"]["base_passed"], 6)
                    self.assertEqual(report["summary"]["passed"], passes)
                    self.assertEqual(report["all_passed"], passes == 6)
