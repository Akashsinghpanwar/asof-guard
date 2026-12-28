"""Exercise actual local Qdrant SDK filtering without network or credentials."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, grade_suite

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("qdrant_client"), "optional Qdrant dependency")
class QdrantDemoTests(unittest.TestCase):
    def test_complete_vector_replays(self):
        from examples.qdrant_demo import capture
        for relative, total, flawed, values in [
            ("examples/corpus.json", 36, 15, 27),
            ("examples/pep719/corpus.json", 132, 72, 96),
        ]:
            rows = json.loads((ROOT / relative).read_text())
            corpus = Corpus.from_json(rows)
            for mode, expected, expected_values in [(False, flawed, values),
                                                    (True, total, total)]:
                with self.subTest(relative=relative, mode=mode):
                    observations = capture(rows, point_in_time=mode)
                    report = grade_suite(corpus, observations, require_complete=True)
                    self.assertTrue(report["coverage"]["complete"])
                    self.assertEqual(report["summary"],
                                     {"total": total, "passed": expected,
                                      "value_correct": expected_values,
                                      "evidence_correct": expected})

    def test_half_open_cutoff_and_ambiguity(self):
        from examples.qdrant_demo import build_store, retrieve
        rows = json.loads((ROOT / "examples/corpus.json").read_text())
        q = {"fact": "refund_days", "effective_on": "2026-02-10",
             "known_on": "2026-03-14"}
        client = build_store(rows)
        try:
            self.assertEqual(retrieve(client, q, point_in_time=True)["source_ids"],
                             ["refund-v1"])
            self.assertEqual(retrieve(client, {**q, "known_on": "2026-03-15"},
                                      point_in_time=True)["source_ids"], ["refund-v1-closed"])
            self.assertEqual(retrieve(client, {**q, "known_on": "2025-11-30"},
                                      point_in_time=True)["status"], "abstain")
        finally:
            client.close()
        client = build_store([*rows, {**rows[0], "source_id": "overlap"}])
        try:
            self.assertEqual(retrieve(client, q, point_in_time=True),
                             {"status": "abstain", "source_ids": []})
        finally:
            client.close()

    def test_cli_pass_and_expected_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "observations.json"
            for mode, expected in [("effective-only", 1), ("as-of", 0)]:
                captured = subprocess.run(
                    [sys.executable, "-m", "examples.qdrant_demo", "--mode", mode],
                    cwd=ROOT, capture_output=True, check=True)
                path.write_bytes(captured.stdout)
                report = subprocess.run(
                    [sys.executable, "-m", "asof_guard", "suite",
                     "examples/corpus.json", str(path), "--require-complete"],
                    cwd=ROOT, capture_output=True)
                self.assertEqual(report.returncode, expected, report.stderr)
                self.assertTrue(json.loads(report.stdout)["coverage"]["complete"])
