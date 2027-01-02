"""Exercise actual LanceDB embedded snapshots, not a mocked vector API."""
import importlib.util
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec("lancedb"), "optional LanceDB integration")
class LanceDBSnapshotTests(unittest.TestCase):
    def test_real_snapshot_and_rank_order(self):
        from examples.lancedb_snapshots.replay import replay
        # No application-level Python network access is needed.
        with patch("socket.socket.connect", side_effect=AssertionError("network not needed")), \
             patch("socket.socket.connect_ex", side_effect=AssertionError("network not needed")):
            reports = replay()
        expected = {
            "old-snapshot": (5, 5, 5),
            "latest-effective-only": (9, 5, 5),
            "latest-postfilter": (8, 8, 8),
            "latest-prefilter": (10, 10, 10),
        }
        for mode, counts in expected.items():
            with self.subTest(mode=mode):
                report = reports[mode]
                summary = report["summary"]
                self.assertEqual(summary["total"], 10)
                self.assertEqual((summary["value_correct"], summary["base_passed"],
                                  summary["passed"]), counts)
                self.assertEqual(summary["citations_in_context"], 10)
        old = reports["old-snapshot"]
        latest = reports["latest-prefilter"]
        self.assertLess(old["version"], latest["version"])
        self.assertEqual(reports["latest-postfilter"]["version"], latest["version"])
        failures = [r for r in reports["latest-postfilter"]["results"] if not r["passed"]]
        self.assertEqual({r["query"]["known_on"] for r in failures},
                         {"2025-12-20", "2026-02-28"})
        self.assertTrue(all("EXPECTED_ANSWER" in r["issues"] for r in failures))
        issues = reports["latest-effective-only"]["results"]
        self.assertEqual(sum("FUTURE_CONTEXT_KNOWLEDGE" in r["issues"] for r in issues), 5)
