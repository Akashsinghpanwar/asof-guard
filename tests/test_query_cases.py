"""Separate generated candidate inputs from evaluator-owned gold decisions."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from asof_guard import Corpus, ContractError, capture_suite, capture_suite_async, grade_suite
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "examples/corpus.json").read_text())


class QueryCasesTests(unittest.TestCase):
    def test_query_only_matches_frozen_gold_matrix_without_oracle(self):
        for path, count in [("examples/corpus.json",36),("examples/pep719/corpus.json",132)]:
            corpus = Corpus.from_json(json.loads((ROOT/path).read_text()))
            gold = corpus.cases()
            with patch.object(Corpus,"decide",side_effect=AssertionError("no oracle")):
                queries = corpus.query_cases(limit=count)
            self.assertEqual(len(queries),count)
            self.assertEqual(queries,[{"case_id":r["case_id"],"query":r["query"]} for r in gold])
            self.assertTrue(all(set(q)=={"case_id","query"} for q in queries))

    def test_preflight_limit_and_order(self):
        corpus=Corpus.from_json(RAW)
        for limit in (True,0,-1,35):
            with self.assertRaises(ContractError):
                corpus.query_cases(limit=limit)
        self.assertEqual(corpus.query_cases(),Corpus.from_json(RAW[::-1]).query_cases())
        self.assertEqual(Corpus([]).query_cases(),[])

    def test_capture_never_materializes_gold(self):
        corpus=Corpus.from_json(RAW)
        def respond(q):
            return retrieve(RAW,q,point_in_time=True)
        async def arespond(q):
            return respond(q)
        with patch.object(Corpus,"decide",side_effect=AssertionError("no oracle")):
            sync=capture_suite(corpus,respond)
            async_result=asyncio.run(capture_suite_async(corpus,arespond,max_concurrency=3))
        self.assertEqual(sync,async_result)
        original=Corpus.decide
        calls=[]
        def counted(instance,q):
            calls.append(q.case_id)
            return original(instance,q)
        with patch.object(Corpus,"decide",counted):
            report=grade_suite(corpus,sync,require_complete=True)
        self.assertEqual(len(calls),36)
        self.assertEqual(report["summary"]["passed"],36)

    def test_cli_export_external_capture_and_grade(self):
        command=[sys.executable,"-m","asof_guard","cases","examples/corpus.json"]
        output=subprocess.run(command+["--queries-only"],cwd=ROOT,capture_output=True)
        self.assertEqual(output.returncode,0,output.stderr)
        batch=json.loads(output.stdout)
        self.assertEqual(set(batch),{"corpus_sha256","cases"})
        self.assertNotIn(b'"expected"',output.stdout)
        observations={"corpus_sha256":batch["corpus_sha256"],"observations":[
            {**row,"response":retrieve(RAW,row["query"],point_in_time=True)}
            for row in batch["cases"]]}
        result=grade_suite(Corpus.from_json(RAW),observations,require_complete=True)
        self.assertTrue(result["coverage"]["complete"])
        self.assertEqual(result["summary"]["passed"],36)
        limited=subprocess.run(command+["--queries-only","--limit","35"],cwd=ROOT,capture_output=True)
        self.assertEqual(limited.returncode,2)
        self.assertEqual(limited.stdout,b"")
