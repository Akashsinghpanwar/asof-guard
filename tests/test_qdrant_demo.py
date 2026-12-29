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

    def test_serialized_context_boundary(self):
        from asof_guard import grade_context_suite
        from examples.qdrant_context_demo import capture
        for relative, total, latest in [
            ("examples/corpus.json", 36, 20),
            ("examples/pep719/corpus.json", 132, 84),
        ]:
            rows = json.loads((ROOT / relative).read_text())
            corpus = Corpus.from_json(rows)
            baseline, good_context = capture(rows, mode="as-of")
            good = grade_context_suite(corpus, baseline, good_context)
            self.assertTrue(good["all_passed"])
            self.assertEqual(good["summary"]["passed"], total)
            for mode in ("effective-only", "drop-ids"):
                with self.subTest(relative=relative, mode=mode):
                    observations, contexts = capture(rows, mode=mode)
                    self.assertEqual(baseline, observations)
                    report = grade_context_suite(corpus, observations, contexts)
                    self.assertTrue(report["context_coverage"]["complete"])
                    self.assertEqual(report["summary"]["base_passed"], total)
                    self.assertFalse(report["all_passed"])
                    if mode == "effective-only":
                        self.assertEqual(report["summary"]["passed"], latest)
                    else:
                        self.assertTrue(all(not r["source_ids"] for r in contexts["contexts"]))
                        # Genuine no-evidence abstentions need no citation.
                        abstentions = sum(not r["response"]["source_ids"]
                                          for r in observations["observations"])
                        self.assertEqual(report["summary"]["passed"], abstentions)
                    self.assertTrue(any("CITATION_NOT_IN_CONTEXT" in r["issues"]
                                        for r in report["results"]))

    def test_context_cli_gate(self):
        for mode, code in [("as-of", 0), ("effective-only", 1), ("drop-ids", 1)]:
            result = subprocess.run([sys.executable, "-m", "examples.qdrant_context_demo",
                                     "--mode", mode], cwd=ROOT, capture_output=True)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertEqual(json.loads(result.stdout)["all_passed"], code == 0)

    def test_chunk_grouping_preserves_version_ambiguity(self):
        from examples.qdrant_chunks_demo import retrieve
        from examples.qdrant_demo import build_store
        from unittest.mock import patch
        rows = json.loads((ROOT / "examples/corpus.json").read_text())
        query = {"fact": "refund_days", "effective_on": "2026-02-10",
                 "known_on": "2026-03-14"}
        # Three chunks from the best-scoring revision can crowd out a
        # distinct overlapping revision. Grouping must happen before limit.
        first = next(r for r in rows if r["source_id"] == "refund-v1")
        overlap = {**first, "source_id": "overlap", "known_from": "2025-11-30"}
        with patch("socket.socket.connect", side_effect=AssertionError("network access")):
            client = build_store(rows, chunks_per_version=3)
            try:
                self.assertEqual(retrieve(client, query, mode="raw-top-two")["status"], "abstain")
                self.assertEqual(retrieve(client, query, mode="grouped")["source_ids"], ["refund-v1"])
                self.assertEqual(retrieve(client, {**query, "known_on": "2026-03-15"},
                                          mode="grouped")["source_ids"], ["refund-v1-closed"])
            finally:
                client.close()
            client = build_store([*rows, overlap], chunks_per_version=3)
            try:
                self.assertEqual(retrieve(client, query, mode="dedup-top-two")["source_ids"], ["refund-v1"])
                self.assertEqual(retrieve(client, query, mode="grouped"),
                                 {"status": "abstain", "source_ids": []})
            finally:
                client.close()

    def test_chunk_grouping_complete_replays(self):
        from examples.qdrant_chunks_demo import capture
        for relative,total,abstentions in [("examples/corpus.json",36,11),
                                            ("examples/pep719/corpus.json",132,78)]:
            rows = json.loads((ROOT / relative).read_text())
            corpus = Corpus.from_json(rows)
            for mode,passed in [("raw-top-two",abstentions),("grouped",total)]:
                with self.subTest(relative=relative,mode=mode):
                    report=grade_suite(corpus,capture(rows,mode=mode),require_complete=True)
                    self.assertTrue(report["coverage"]["complete"])
                    self.assertEqual(report["summary"]["passed"],passed)

    def test_chunk_grouping_cli(self):
        for mode,code in [("raw-top-two",1),("grouped",0)]:
            r=subprocess.run([sys.executable,"-m","examples.qdrant_chunks_demo","--mode",mode],
                             cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(r.returncode,code,r.stderr)
            self.assertTrue(json.loads(r.stdout)["coverage"]["complete"])
