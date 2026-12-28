"""Check actual cached responses and complete fixture replays."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, Query, grade, grade_suite
from examples.cache_demo import CachedRetriever, capture

ROOT = Path(__file__).resolve().parents[1]


class CacheDemoTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.rows)
        self.early = {"fact": "refund_days", "effective_on": "2026-02-10",
                      "known_on": "2026-02-10"}
        self.late = {**self.early, "known_on": "2026-03-15"}

    def test_late_warm_copies_future_evidence_even_when_value_matches(self):
        bad = CachedRetriever(self.rows, complete_key=False)
        self.assertEqual(bad(self.late)["source_ids"], ["refund-v1-closed"])
        early = bad(self.early)
        self.assertEqual(early["value"], 30)
        report = grade(self.corpus, Query.from_dict(self.early), early)
        self.assertTrue(report["value_ok"])
        self.assertFalse(report["evidence_ok"])
        self.assertIn("FUTURE_KNOWLEDGE", report["issues"])
        self.assertEqual(bad.misses, 1)

    def test_both_dates_isolate_cache_and_reuse_exact_lookup(self):
        good = CachedRetriever(self.rows, complete_key=True)
        self.assertEqual(good(self.late)["source_ids"], ["refund-v1-closed"])
        first = good(self.early)
        self.assertEqual(first["source_ids"], ["refund-v1"])
        first["source_ids"].clear()
        self.assertEqual(good(self.early)["source_ids"], ["refund-v1"])
        self.assertEqual(good.misses, 2)

    def test_complete_replays_both_warm_orders(self):
        for path, total, oldest, newest in [
            ("examples/corpus.json", 36, 11, 15),
            ("examples/pep719/corpus.json", 132, 78, 78),
        ]:
            rows = json.loads((ROOT / path).read_text())
            corpus = Corpus.from_json(rows)
            for warm, baseline in [("oldest", oldest), ("newest", newest)]:
                for key, expected in [(False, baseline), (True, total)]:
                    with self.subTest(path=path, warm=warm, complete_key=key):
                        report = grade_suite(corpus, capture(rows, complete_key=key, warm=warm),
                                             require_complete=True)
                        self.assertTrue(report["coverage"]["complete"])
                        self.assertEqual(report["summary"]["passed"], expected)

    def test_cli_capture_and_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "observations.json"
            for key, code in [("effective-only", 1), ("both-dates", 0)]:
                result = subprocess.run(
                    [sys.executable, "-m", "examples.cache_demo",
                     "--key", key, "--warm", "newest"], cwd=ROOT,
                    capture_output=True, check=True)
                path.write_bytes(result.stdout)
                report = subprocess.run(
                    [sys.executable, "-m", "asof_guard", "suite",
                     "examples/corpus.json", str(path), "--require-complete"],
                    cwd=ROOT, capture_output=True)
                self.assertEqual(report.returncode, code, report.stderr)
                self.assertTrue(json.loads(report.stdout)["coverage"]["complete"])
