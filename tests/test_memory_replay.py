import unittest

from examples.agent_memory.replay import CASES, replay


class AgentMemoryReplayTests(unittest.TestCase):
    def test_late_memory_event_and_same_value_correction(self):
        result = replay()
        expected = {
            "two-clock": (8, 8, 8, 8),
            "latest-only": (4, 2, 8, 2),
            "effective-only": (6, 4, 8, 4),
            "known-history": (8, 8, 8, 8),
            "future-context": (8, 8, 8, 3),
        }
        for mode, counts in expected.items():
            with self.subTest(mode=mode):
                summary = result[mode]["summary"]
                self.assertEqual(tuple(summary[key] for key in (
                    "value_correct", "evidence_correct", "citations_in_context", "passed")), counts)
        clean = result["two-clock"]["cases"]
        # Assert exact scenario labels independent of package plan and retrieval.
        rows = {(r["query"]["effective_on"], r["query"]["known_on"]): r for r in clean}
        self.assertEqual(len(rows), len(CASES))
        for effective, known, value, eid in CASES:
            with self.subTest(effective=effective, known=known):
                row = rows[("2026-" + effective, "2026-" + known)]
                self.assertEqual(row["expected"]["status"], "answer" if eid else "abstain")
                self.assertEqual(row["expected"].get("value"), value)
                self.assertEqual(row["expected"]["source_ids"], [eid] if eid else [])
                self.assertTrue(row["passed"])
        leaked = result["future-context"]["cases"]
        self.assertEqual(sum("FUTURE_CONTEXT_KNOWLEDGE" in r["issues"] for r in leaked), 5)
        self.assertTrue(all(r["base_passed"] and r["citations_in_context"] for r in leaked))
        self.assertEqual(sum("FUTURE_KNOWLEDGE" in r["issues"]
                             for r in result["effective-only"]["cases"]), 4)
