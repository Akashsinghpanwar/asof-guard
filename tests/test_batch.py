import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from asof_guard import Corpus, ContractError, assemble_batch, grade_suite
from examples.pep719.replay import capture
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "examples/corpus.json").read_text())


def encode(data):
    return [json.dumps({"corpus_sha256": data["corpus_sha256"],
                       "case_id": row["case_id"], "response": row["response"]})
            for row in reversed(data["observations"])]


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus.from_json(RAW)
        self.rows = [{"corpus_sha256": self.corpus.sha256,
                      "case_id": case["case_id"],
                      "response": retrieve(RAW, case["query"], point_in_time=True)}
                     for case in self.corpus.query_cases()]
        self.lines = [json.dumps(row) for row in reversed(self.rows)]

    def test_shuffled_results_and_oracle_separation(self):
        with patch.object(Corpus, "decide", side_effect=AssertionError("oracle called")):
            data = assemble_batch(self.corpus, iter(self.lines))
        report = grade_suite(self.corpus, data, require_complete=True)
        self.assertTrue(report["coverage"]["complete"])
        self.assertEqual(report["summary"]["passed"], 36)
        self.assertEqual([r["case_id"] for r in data["observations"]],
                         [r["case_id"] for r in self.rows])

    def test_missing_and_empty_are_not_fabricated(self):
        for lines, n in [(self.lines[:-1], 35), ([], 0)]:
            data = assemble_batch(self.corpus, lines)
            report = grade_suite(self.corpus, data, require_complete=True)
            self.assertFalse(report["coverage"]["complete"])
            self.assertEqual(report["coverage"]["observed"], n)
            self.assertEqual(len(report["coverage"]["missing_case_ids"]), 36-n)

    def test_reject_invalid_identity_and_payload(self):
        row = self.rows[0]
        invalid = [dict(row, corpus_sha256="old"), dict(row, case_id="unknown"),
                   dict(row, case_id=[]), dict(row, query={}),
                   dict(row, response={"status":"answer","value":None,"source_ids":[]}),
                   dict(row, response={"status":"answer","value":float("nan"),"source_ids":[]})]
        for item in invalid:
            with self.subTest(item=item), self.assertRaisesRegex(ContractError, "batch line 2"):
                assemble_batch(self.corpus, [self.lines[0], json.dumps(item)])
        for line in ["", "{", '{"case_id":"a","case_id":"b"}', self.lines[0]]:
            with self.assertRaisesRegex(ContractError, "batch line 2"):
                assemble_batch(self.corpus, [self.lines[0], line])
        with self.assertRaises(ContractError):
            assemble_batch(self.corpus, [], limit=35)

    def test_archived_replay_exact_parity(self):
        corpus = Corpus.from_json(json.loads((ROOT / "examples/pep719/corpus.json").read_text()))
        for as_of, passes in [(True,132), (False,72)]:
            captured = capture(as_of)
            assembled = assemble_batch(corpus, encode(captured))
            self.assertEqual(assembled, captured)
            self.assertEqual(grade_suite(corpus, assembled, require_complete=True)["summary"]["passed"], passes)

    def test_cli_fails_without_partial_output(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "responses.jsonl"
            cmd = [sys.executable, "-m", "asof_guard", "assemble", "examples/corpus.json", str(path)]
            path.write_text("\n".join(self.lines) + "\n")
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), assemble_batch(self.corpus, self.lines))
            path.write_text("\n".join(self.lines + [self.lines[0]]) + "\n")
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
            self.assertIn(b"batch line 37", result.stderr)


class PendingBatchTests(unittest.TestCase):
    setUp = BatchTests.setUp
    def test_pending_query_only_and_resume(self):
        from asof_guard import pending_batch_queries
        partial = self.lines[3:]
        with patch.object(Corpus, "decide", side_effect=AssertionError("oracle called")):
            missing = pending_batch_queries(self.corpus, iter(partial))
        self.assertEqual(missing, {"corpus_sha256": self.corpus.sha256,
            "cases": self.corpus.query_cases()[-3:]})
        merged = assemble_batch(self.corpus, partial + self.lines[:3])
        self.assertEqual(grade_suite(self.corpus, merged, require_complete=True)["summary"]["passed"],36)
        self.assertEqual(pending_batch_queries(self.corpus, self.lines)["cases"], [])
        self.assertEqual(pending_batch_queries(self.corpus, [])["cases"], self.corpus.query_cases())

    def test_wrong_answers_are_not_pending(self):
        from asof_guard import pending_batch_queries
        wrong = [json.dumps(dict(row, response={"status":"answer","value":999,"source_ids":[]})) for row in self.rows]
        self.assertEqual(pending_batch_queries(self.corpus, wrong)["cases"], [])
        self.assertFalse(all(r["passed"] for r in grade_suite(self.corpus, assemble_batch(self.corpus,wrong), require_complete=True)["results"]))

    def test_custom_plan_and_invalid_inputs(self):
        from asof_guard import pending_batch_queries, make_query_plan
        cases = self.corpus.query_cases()[::11]
        plan = make_query_plan(self.corpus, [r["query"] for r in cases])
        one = json.dumps(self.rows[0])
        self.assertEqual(pending_batch_queries(self.corpus,[one],query_plan=plan)["cases"],cases[1:])
        for invalid in [[one,one], [self.lines[0]], [json.dumps(dict(self.rows[0],corpus_sha256="stale"))], ["{"], ['{"x":1,"x":2}']]:
            with self.subTest(invalid=invalid), self.assertRaises(ContractError):
                pending_batch_queries(self.corpus,invalid,query_plan=plan)
        with self.assertRaises(ContractError):
            pending_batch_queries(self.corpus,[],limit=1)

    def test_archive_resume_and_cli(self):
        from asof_guard import pending_batch_queries
        corpus=Corpus.from_json(json.loads((ROOT/"examples/pep719/corpus.json").read_text()))
        captured=capture(True)
        lines=encode(captured)
        partial=lines[:100]
        pending=pending_batch_queries(corpus,partial)
        self.assertEqual(len(pending["cases"]),32)
        self.assertEqual(pending["cases"],corpus.query_cases()[:32])
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"part.jsonl"
            path.write_text("\n".join(partial)+"\n")
            cmd=[sys.executable,"-m","asof_guard","pending","examples/pep719/corpus.json",str(path)]
            result=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),pending)
            path.write_text("\n".join(partial+[partial[0]])+"\n")
            result=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertEqual(result.stdout,b"")
        merged=assemble_batch(corpus,partial+lines[100:])
        self.assertEqual(merged,captured)
        self.assertEqual(grade_suite(corpus,merged,require_complete=True)["summary"]["passed"],132)
