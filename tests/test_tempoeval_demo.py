"""Actual optional TempoEval metrics measure different properties."""
import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("tempoeval"), "optional TempoEval")
class TempoEvalDemoTests(unittest.TestCase):
    def test_three_independent_context_conditions(self):
        from examples.tempoeval_demo import replay
        observed = replay()
        for name, recall, eligible, strict in (
            ("eligible", 1.0, True, True),
            ("wrong_edition", 0.0, False, False),
            ("uncited_future", 1.0, True, False),
        ):
            self.assertEqual(observed[name], {
                "focus_year_precision": 1.0, "gold_id_recall": recall,
                "value_correct": True, "eligible_citation": eligible,
                "strict_context_pass": strict})
