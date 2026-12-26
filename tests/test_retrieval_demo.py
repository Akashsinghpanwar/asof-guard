"""Verify the example through the public suite and CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, Query, grade, grade_suite
from examples.retrieval_demo import capture, retrieve

ROOT = Path(__file__).resolve().parents[1]


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.rows)

    def test_baseline_known_cutoff_bug(self):
        q = json.loads((ROOT / "examples/query.json").read_text())
        wrong = retrieve(self.rows, q, point_in_time=False)
        correct = retrieve(self.rows, q, point_in_time=True)
        self.assertEqual(wrong["value"], correct["value"])
        self.assertEqual(wrong["source_ids"], ["refund-v1-closed"])
        self.assertEqual(correct["source_ids"], ["refund-v1"])
        failed = grade(self.corpus, Query.from_dict(q), wrong)
        self.assertTrue(failed["value_ok"])
        self.assertFalse(failed["evidence_ok"])
        self.assertIn("FUTURE_KNOWLEDGE", failed["issues"])

    def test_full_matrix_independent_retrieval(self):
        bad = grade_suite(self.corpus, capture(self.rows, point_in_time=False), require_complete=True)
        good = grade_suite(self.corpus, capture(self.rows, point_in_time=True), require_complete=True)
        self.assertTrue(bad["coverage"]["complete"])
        self.assertTrue(good["coverage"]["complete"])
        self.assertEqual(bad["summary"], {"total":36, "passed":15, "value_correct":27, "evidence_correct":15})
        self.assertEqual(good["summary"], {"total":36, "passed":36, "value_correct":36, "evidence_correct":36})
        self.assertEqual(sum(x["value_ok"] and not x["evidence_ok"] for x in bad["results"]), 12)

    def test_no_eligible_or_ambiguous_retrieval_abstains(self):
        q = json.loads((ROOT / "examples/query.json").read_text())
        duplicated = [*self.rows, {**self.rows[0], "source_id": "ambiguous"}]
        self.assertEqual(retrieve(duplicated, q, point_in_time=True), {"status":"abstain", "source_ids":[]})
        self.assertEqual(retrieve(self.rows, {**q, "known_on":"2025-01-01"}, point_in_time=True),
                         {"status":"abstain", "source_ids":[]})

    def test_documented_end_to_end_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            observations = Path(tmp) / "observations.json"
            for mode, code in [("effective-only", 1), ("as-of", 0)]:
                with self.subTest(mode=mode):
                    captured = subprocess.run([sys.executable, "-m", "examples.retrieval_demo", "--mode", mode],
                                              cwd=ROOT, capture_output=True, check=True)
                    observations.write_bytes(captured.stdout)
                    report = subprocess.run([sys.executable, "-m", "asof_guard", "suite",
                                             "examples/corpus.json", str(observations), "--require-complete"],
                                            cwd=ROOT, capture_output=True)
                    self.assertEqual(report.returncode, code, report.stderr)
                    self.assertTrue(json.loads(report.stdout)["coverage"]["complete"])
