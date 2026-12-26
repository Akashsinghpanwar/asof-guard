"""Exercise actual SQLite lookups, scalar preservation and CLI regression gates."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, grade_suite
from examples.sqlite_demo import capture, load_snapshot, retrieve

ROOT = Path(__file__).resolve().parents[1]


class SQLiteDemoTests(unittest.TestCase):
    def test_both_frozen_matrices(self):
        for fixture, total, value, evidence in [
            ("examples/corpus.json", 36, 27, 15),
            ("examples/pep719/corpus.json", 132, 96, 72),
        ]:
            with self.subTest(fixture=fixture):
                rows = json.loads((ROOT / fixture).read_text())
                corpus = Corpus.from_json(rows)
                bad = grade_suite(corpus, capture(rows, point_in_time=False), require_complete=True)
                good = grade_suite(corpus, capture(rows, point_in_time=True), require_complete=True)
                self.assertTrue(bad["coverage"]["complete"])
                self.assertTrue(good["coverage"]["complete"])
                self.assertEqual(bad["summary"], {"total": total, "passed": evidence,
                    "value_correct": value, "evidence_correct": evidence})
                self.assertEqual(good["summary"], {"total": total, "passed": total,
                    "value_correct": total, "evidence_correct": total})

    def test_scalar_types_and_parameter_binding(self):
        values = [True, False, 1, 1.0, 10**40, -0.0, "1", "東京", "a' OR 1=1 --"]
        rows = [{"source_id": f"v{i}", "fact": f"key{i}' OR 1=1 --",
                 "value": value, "effective_from": "2024-01-01",
                 "known_from": "2024-02-01"} for i, value in enumerate(values)]
        with closing(sqlite3.connect(":memory:")) as conn:
            load_snapshot(conn, rows)
            for row in rows:
                with self.subTest(value=row["value"]):
                    response = retrieve(conn, {"fact": row["fact"],
                        "effective_on": "2024-01-01", "known_on": "2024-02-01"}, point_in_time=True)
                    self.assertEqual(response["source_ids"], [row["source_id"]])
                    self.assertEqual(json.dumps(response["value"]), json.dumps(row["value"]))
            self.assertEqual(retrieve(conn, {"fact": "' OR 1=1 --",
                "effective_on": "2024-01-01", "known_on": "2024-02-01"}, point_in_time=True),
                {"status": "abstain", "source_ids": []})

    def test_exclusive_ends_and_ambiguity(self):
        row = {"source_id": "a", "fact": "f", "value": 7,
               "effective_from": "2024-01-01", "effective_to": "2024-02-01",
               "known_from": "2024-01-05", "known_to": "2024-03-01"}
        q = {"fact": "f", "effective_on": "2024-01-01", "known_on": "2024-01-05"}
        with closing(sqlite3.connect(":memory:")) as conn:
            load_snapshot(conn, [row])
            self.assertEqual(retrieve(conn, q, point_in_time=True)["status"], "answer")
            for edit in [{"effective_on": "2024-02-01"}, {"known_on": "2024-03-01"},
                         {"effective_on": "2023-12-31"}, {"known_on": "2024-01-04"}]:
                self.assertEqual(retrieve(conn, {**q, **edit}, point_in_time=True)["status"], "abstain")
        with closing(sqlite3.connect(":memory:")) as conn:
            load_snapshot(conn, [row, {**row, "source_id": "b"}])
            self.assertEqual(retrieve(conn, q, point_in_time=True),
                             {"status": "abstain", "source_ids": []})

    def test_cli_produces_complete_observations_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            observations = Path(tmp) / "observations.json"
            for mode, code in [("effective-only", 1), ("as-of", 0)]:
                with self.subTest(mode=mode):
                    captured = subprocess.run([sys.executable, "-m", "examples.sqlite_demo",
                        "--corpus", "examples/pep719/corpus.json", "--mode", mode],
                        cwd=ROOT, capture_output=True, check=True)
                    observations.write_bytes(captured.stdout)
                    report = subprocess.run([sys.executable, "-m", "asof_guard", "suite",
                        "examples/pep719/corpus.json", str(observations), "--require-complete"],
                        cwd=ROOT, capture_output=True)
                    self.assertEqual(report.returncode, code, report.stderr)
                    self.assertTrue(json.loads(report.stdout)["coverage"]["complete"])
