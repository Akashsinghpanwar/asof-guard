"""Custom query plans are exact coverage contracts, not candidate labels."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from asof_guard import (Corpus, ContractError, make_query_plan, capture_suite,
                        capture_suite_async, assemble_batch, grade_suite, compare_suites, markdown_summary, junit_xml)
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "examples/corpus.json").read_text())
        self.queries = json.loads((ROOT / "examples/custom_queries.json").read_text())
        self.corpus = Corpus.from_json(self.rows)
        self.plan = make_query_plan(self.corpus, self.queries)

    def capture(self, point_in_time=True):
        return capture_suite(self.corpus,
                             lambda q: retrieve(self.rows, q, point_in_time=point_in_time),
                             query_plan=self.plan)

    def test_exact_plan_capture_and_comparison(self):
        with patch.object(Corpus, "decide", side_effect=AssertionError("gold accessed")):
            plan = make_query_plan(self.corpus, self.queries)
            good = self.capture()
            bad = self.capture(False)
        self.assertEqual(plan, self.plan)
        self.assertEqual([row["query"] for row in good["observations"]], self.queries)
        self.assertEqual(len(good["observations"]), 3)
        report = grade_suite(self.corpus, good, query_plan=self.plan)
        self.assertTrue(report["coverage"]["complete"])
        self.assertEqual(report["coverage"]["scope"], "query_plan")
        self.assertEqual(len(report["coverage"]["plan_sha256"]), 64)
        self.assertIn("Explicit query-plan coverage", markdown_summary(report))
        self.assertIn("coverage.plan_sha256", junit_xml(report))
        self.assertEqual(report["summary"]["passed"], 3)
        self.assertFalse(grade_suite(self.corpus, good, require_complete=True)["coverage"]["complete"])
        self.assertEqual(grade_suite(self.corpus, bad, query_plan=self.plan)["summary"]["passed"], 2)
        self.assertTrue(compare_suites(self.corpus, bad, good, query_plan=self.plan)["no_regressions"])
        self.assertFalse(compare_suites(self.corpus, good, bad, query_plan=self.plan)["no_regressions"])

    def test_reject_bad_plan_before_calls(self):
        invalid = [deepcopy(self.plan) for _ in range(4)]
        invalid[0]["corpus_sha256"] = "old"
        invalid[1]["cases"][0]["case_id"] = "invented"
        invalid[2]["cases"].append(invalid[2]["cases"][0])
        invalid[3]["cases"][0]["expected"] = {}
        invalid += [{"corpus_sha256": self.corpus.sha256, "cases": []}, []]
        for plan in invalid:
            with self.subTest(plan=plan), self.assertRaises(ContractError):
                capture_suite(self.corpus, lambda q: self.fail("called"), query_plan=plan)
        with self.assertRaises(ContractError):
            make_query_plan(self.corpus, self.queries + [self.queries[0]])
        with self.assertRaises(ContractError):
            make_query_plan(self.corpus, self.queries, limit=2)

    def test_async_capture_and_shuffled_external_assembly(self):
        async def respond(q):
            return retrieve(self.rows, q, point_in_time=True)
        captured = asyncio.run(capture_suite_async(self.corpus, respond, max_concurrency=2,
                                                  query_plan=self.plan))
        self.assertEqual(captured, self.capture())
        lines = [json.dumps({"corpus_sha256": self.corpus.sha256, "case_id": row["case_id"],
                             "response": row["response"]})
                 for row in reversed(captured["observations"])]
        with patch.object(Corpus, "decide", side_effect=AssertionError("gold accessed")):
            self.assertEqual(assemble_batch(self.corpus, lines, query_plan=self.plan), captured)
        partial = assemble_batch(self.corpus, lines[:-1], query_plan=self.plan)
        self.assertFalse(grade_suite(self.corpus, partial, query_plan=self.plan)["coverage"]["complete"])
        self.assertFalse(compare_suites(self.corpus, captured, partial, query_plan=self.plan)["comparable"])
        with self.assertRaises(ContractError):
            assemble_batch(self.corpus, lines + [lines[0]], query_plan=self.plan)
        with self.assertRaises(ContractError):
            assemble_batch(self.corpus, lines)  # custom dates not in matrix

    def test_unexpected_and_duplicate_observations(self):
        extra = capture_suite(self.corpus, lambda q: retrieve(self.rows, q, point_in_time=True))
        data = self.capture()
        data["observations"].append(extra["observations"][0])
        report = grade_suite(self.corpus, data, query_plan=self.plan)
        self.assertFalse(report["coverage"]["complete"])
        self.assertEqual(len(report["coverage"]["unexpected_case_ids"]), 1)
        data["observations"].append(data["observations"][0])
        with self.assertRaises(ContractError):
            grade_suite(self.corpus, data, query_plan=self.plan)

    def test_cli_workflow(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            plan = td / "plan.json"
            responses = td / "responses.jsonl"
            observations = td / "observed.json"
            corpus = str(ROOT / "examples/corpus.json")
            def cli(*args):
                return subprocess.run([sys.executable, "-m", "asof_guard", *map(str, args)],
                                      cwd=ROOT, capture_output=True)
            planned = cli("plan", corpus, ROOT / "examples/custom_queries.json")
            self.assertEqual(planned.returncode, 0, planned.stderr)
            plan.write_bytes(planned.stdout)
            records = [json.dumps({"corpus_sha256": self.corpus.sha256, "case_id": r["case_id"],
                                   "response": r["response"]})
                       for r in self.capture()["observations"]]
            for lines, expected in [(records, 0), (records[:-1], 1), ([], 1)]:
                responses.write_text("".join(line + "\n" for line in lines))
                joined = cli("assemble", corpus, responses, "--plan", plan)
                self.assertEqual(joined.returncode, 0, joined.stderr)
                observations.write_bytes(joined.stdout)
                graded = cli("suite", corpus, observations, "--plan", plan)
                self.assertEqual(graded.returncode, expected, graded.stderr)
            plan.write_text("null")
            bad = cli("suite", corpus, observations, "--plan", plan)
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(bad.stdout, b"")
