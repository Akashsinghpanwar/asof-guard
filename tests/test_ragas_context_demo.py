"""Verify actual Ragas ID metrics and the paired strict knowledge gate."""
import asyncio
import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("ragas"), "optional Ragas")
class RagasContextTests(unittest.TestCase):
    def test_equal_retrieval_scores_but_future_context_regression(self):
        from examples.ragas_context_demo import replay
        result = asyncio.run(replay())
        for label in ("earlier_background", "future_background"):
            self.assertEqual(result["retrieval"][label],
                             {"id_precision": 0.5, "id_recall": 1.0})
        for label in ("baseline", "candidate"):
            self.assertEqual(result[label]["base_passed"], 1)
            self.assertEqual(result[label]["citations_in_context"], 1)
        self.assertEqual(result["baseline"]["passed"], 1)
        self.assertEqual(result["candidate"]["passed"], 0)
        self.assertEqual(result["knowledge_transitions"],
                         {"improved": 0, "regressed": 1, "unchanged": 0})
        self.assertFalse(result["no_regressions"])
