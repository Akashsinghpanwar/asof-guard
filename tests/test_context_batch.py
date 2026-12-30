"""Independent asynchronous runner exports bind to acquisition-time IDs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from asof_guard import (Corpus, ContractError, assemble_batch, assemble_context_batch,
                       pending_batch_queries, grade_context_suite, make_query_plan)
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]
A, B = "a"*32, "b"*32


def rows_for(raw, corpus, *, capture_id=A):
    answers, contexts = [], []
    for case in corpus.query_cases():
        row = {"corpus_sha256": corpus.sha256, "case_id": case["case_id"], "capture_id": capture_id}
        response = retrieve(raw, case["query"], point_in_time=True)
        # Separate fixture retrieval and serialization, never evaluator gold.
        ids = json.loads(json.dumps(retrieve(raw, case["query"], point_in_time=True)["source_ids"]))
        answers.append({**row, "response": response})
        contexts.append({**row, "source_ids": ids})
    return answers, contexts


def lines(rows):
    return [json.dumps(row) for row in rows]


class ContextBatchTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT / "examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.raw)
        self.answers, self.contexts = rows_for(self.raw, self.corpus)

    def test_independent_shuffled_import_both_frozen_fixtures(self):
        for path, count in (("examples/corpus.json", 36), ("examples/pep719/corpus.json", 132)):
            raw = json.loads((ROOT / path).read_text())
            corpus = Corpus.from_json(raw)
            answers, contexts = rows_for(raw, corpus)
            with patch.object(Corpus, "decide", side_effect=AssertionError("oracle consulted")):
                obs = assemble_batch(corpus, lines(list(reversed(answers))), capture_id=A)
                ctx = assemble_context_batch(corpus, lines(contexts[1::2]+contexts[::2]), capture_id=A)
            report = grade_context_suite(corpus, obs, ctx, require_capture_id=True, require_known_context=True)
            self.assertEqual(report["summary"]["passed"], count)
            self.assertTrue(report["all_passed"])
            self.assertTrue(report["matched_capture_id"])
            self.assertEqual([r["case_id"] for r in ctx["contexts"]],
                             [r["case_id"] for r in obs["observations"]])

    def test_invalid_rows_and_cross_run_artifacts(self):
        for orig, function, payload in ((self.answers, assemble_batch, "response"),
                                         (self.contexts, assemble_context_batch, "source_ids")):
            row = orig[0]
            missing = dict(row)
            del missing["capture_id"]
            for invalid in [missing, {**row, "capture_id": B}, {**row, "capture_id": "private-secret"},
                            {**row, "corpus_sha256": "stale"}, {**row, "case_id": "unknown"},
                            {**row, "private-key": "SENSITIVE"}, {**row, payload: None}]:
                with self.assertRaises(ContractError) as err:
                    function(self.corpus, lines([orig[1], invalid]), capture_id=A)
                self.assertIn("batch line 2", str(err.exception))
                self.assertNotIn("private", str(err.exception))
            for invalid in (lines([row, row]), ['{"secret":1,"secret":2}'], [""]):
                with self.assertRaises(ContractError):
                    function(self.corpus, invalid, capture_id=A)
            with self.assertRaises(ContractError):
                function(self.corpus, [], capture_id="invalid")
        with self.assertRaises(ContractError):  # cannot silently strip binding
            assemble_batch(self.corpus, lines(self.answers))
        with self.assertRaises(ContractError):
            assemble_context_batch(self.corpus, lines([{**self.contexts[0], "source_ids": ["x","x"]}]), capture_id=A)
        obs = assemble_batch(self.corpus, lines(self.answers), capture_id=A)
        ctx = assemble_context_batch(self.corpus, lines([{**r, "capture_id": B} for r in self.contexts]), capture_id=B)
        with self.assertRaises(ContractError):
            grade_context_suite(self.corpus, obs, ctx, require_capture_id=True)

    def test_missing_context_and_explicit_empty_are_distinct(self):
        obs = assemble_batch(self.corpus, lines(self.answers), capture_id=A)
        ctx = assemble_context_batch(self.corpus, lines(self.contexts[1:]), capture_id=A)
        report = grade_context_suite(self.corpus, obs, ctx, require_capture_id=True)
        self.assertFalse(report["all_passed"])
        self.assertEqual(report["context_coverage"]["covered"], 35)
        self.assertIn("MISSING_CONTEXT", report["results"][0]["issues"])
        ctx = assemble_context_batch(self.corpus, lines([{**self.contexts[0], "source_ids": []}]+self.contexts[1:]),
                                     capture_id=A)
        self.assertTrue(grade_context_suite(self.corpus, obs, ctx, require_capture_id=True)["context_coverage"]["complete"])
        contaminated = [{**self.contexts[0], "source_ids": self.contexts[0]["source_ids"]+["unknown-source"]}] + self.contexts[1:]
        ctx = assemble_context_batch(self.corpus, lines(contaminated), capture_id=A)
        report = grade_context_suite(self.corpus, obs, ctx, require_known_context=True, require_capture_id=True)
        self.assertIn("UNKNOWN_CONTEXT_SOURCE", report["results"][0]["issues"])

    def test_custom_plan_and_pending_keep_original_run(self):
        cases = self.corpus.query_cases()[::11]
        ids = {case["case_id"] for case in cases}
        plan = make_query_plan(self.corpus, [case["query"] for case in cases])
        answers = [r for r in self.answers if r["case_id"] in ids]
        contexts = [r for r in self.contexts if r["case_id"] in ids]
        self.assertEqual(pending_batch_queries(self.corpus, lines(answers[1:]), query_plan=plan,
                                              capture_id=A)["cases"], cases[:1])
        with self.assertRaises(ContractError):
            pending_batch_queries(self.corpus, lines([{**answers[0], "capture_id": B}]),
                                  query_plan=plan, capture_id=A)
        obs = assemble_batch(self.corpus, lines(answers), capture_id=A, query_plan=plan)
        ctx = assemble_context_batch(self.corpus, lines(contexts), capture_id=A, query_plan=plan)
        self.assertTrue(grade_context_suite(self.corpus, obs, ctx, query_plan=plan,
                                            require_capture_id=True)["all_passed"])

    def test_cli_tagged_export_and_invalid_no_output(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"rows.jsonl"
            for command, rows in (("assemble", self.answers), ("assemble-context", self.contexts)):
                base=[sys.executable, "-m", "asof_guard", command, "examples/corpus.json", str(path), "--capture-id", A]
                path.write_text("\n".join(lines(rows))+"\n")
                out=subprocess.run(base,cwd=ROOT,capture_output=True)
                self.assertEqual(out.returncode,0,out.stderr)
                self.assertEqual(json.loads(out.stdout)["capture_id"],A)
                path.write_text("\n".join(lines(rows[:-1]+[{**rows[-1],"capture_id":B}]))+"\n")
                refused=subprocess.run(base,cwd=ROOT,capture_output=True)
                self.assertEqual((refused.returncode,refused.stdout),(2,b""))
                self.assertNotIn(B.encode(),refused.stderr)
