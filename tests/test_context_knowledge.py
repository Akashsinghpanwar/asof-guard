"""Uncited future evidence can contaminate an otherwise correct model input."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from asof_guard import (Corpus, ContractError, capture_context_suite,
                        grade_context_suite, make_query_plan)
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


class ContextKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT / "examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.raw)
        self.obs, self.clean = capture_context_suite(
            self.corpus, lambda q: {"response": retrieve(self.raw, q, point_in_time=True),
                                    "context_source_ids": retrieve(self.raw, q, point_in_time=True)["source_ids"]})

    def test_uncited_future_in_full_scope(self):
        contaminated = deepcopy(self.clean)
        queries = {row["case_id"]: row["query"] for row in self.corpus.query_cases()}
        expected = 0
        for row in contaminated["contexts"]:
            cutoff = queries[row["case_id"]]["known_on"]
            future = [r["source_id"] for r in self.raw if r["known_from"] > cutoff]
            row["source_ids"].extend(future)
            expected += bool(future)
        self.assertGreater(expected, 0)
        self.assertTrue(grade_context_suite(self.corpus, self.obs, contaminated)["all_passed"])
        strict = grade_context_suite(self.corpus, self.obs, contaminated, require_known_context=True)
        self.assertFalse(strict["all_passed"])
        self.assertEqual(strict["summary"]["base_passed"], 36)
        self.assertEqual(strict["summary"]["citations_in_context"], 36)
        self.assertEqual(strict["summary"]["known_context_passed"], 36 - expected)
        self.assertEqual(strict["summary"]["passed"], 36 - expected)
        self.assertEqual(sum("FUTURE_CONTEXT_KNOWLEDGE" in r["issues"] for r in strict["results"]), expected)
        self.assertTrue(grade_context_suite(self.corpus, self.obs, self.clean, require_known_context=True)["all_passed"])

    def test_frozen_demo(self):
        from examples.context_knowledge_demo import replay
        for fixture, total, future in (("examples/corpus.json", 36, 30),
                                       ("examples/pep719/corpus.json", 132, 108)):
            with self.subTest(fixture=fixture):
                result = replay(json.loads((ROOT / fixture).read_text()))
                self.assertEqual(result["ordinary"]["passed"], total)
                self.assertEqual(result["strict"]["citations_in_context"], total)
                self.assertEqual(result["future_context_cases"], future)
                self.assertEqual(result["strict"]["passed"], total - future)

    def test_cutoff_exact_and_other_fact_and_expired_background(self):
        corpus = Corpus.from_json(self.raw + [
            dict(source_id="other-future", fact="other", value=1, effective_from="2025-01-01", known_from="2026-03-16"),
            dict(source_id="announced-future", fact="other", value=2, effective_from="2027-01-01", known_from="2026-03-15"),
        ])
        plan = make_query_plan(corpus, [dict(fact="refund_days", effective_on="2026-02-10", known_on="2026-03-15")])
        def response(q):
            return {"response": {"status":"answer", "value":30, "source_ids":["refund-v1-closed"]},
                    "context_source_ids": ["refund-v1-closed", "refund-v1", "announced-future"]}
        obs, context = capture_context_suite(corpus, response, query_plan=plan)
        self.assertTrue(grade_context_suite(corpus, obs, context, query_plan=plan,
                                           require_known_context=True)["all_passed"])
        context["contexts"][0]["source_ids"].extend(["other-future", "unknown-private"])
        report = grade_context_suite(corpus, obs, context, query_plan=plan, require_known_context=True)
        self.assertEqual(report["results"][0]["future_context_source_ids"], ["other-future"])
        self.assertEqual(report["results"][0]["unknown_context_source_ids"], ["unknown-private"])
        self.assertTrue(report["results"][0]["citations_in_context"])
        self.assertFalse(report["all_passed"])

    def test_missing_context_and_bad_mode(self):
        context = deepcopy(self.clean)
        context["contexts"].pop()
        report = grade_context_suite(self.corpus, self.obs, context, require_known_context=True)
        self.assertFalse(report["all_passed"])
        self.assertEqual(report["summary"]["known_context_passed"], 35)
        with self.assertRaises(ContractError):
            grade_context_suite(self.corpus, self.obs, context, require_known_context="false")

    def test_cli_outputs_and_redaction(self):
        context = deepcopy(self.clean)
        context["contexts"][0]["source_ids"].append("private-unknown&<id>")
        with tempfile.TemporaryDirectory() as tmp:
            obs, ctx = Path(tmp) / "obs.json", Path(tmp) / "ctx.json"
            obs.write_text(json.dumps(self.obs))
            ctx.write_text(json.dumps(context))
            args = [sys.executable, "-m", "asof_guard", "context-suite",
                    "examples/corpus.json", str(obs), str(ctx)]
            baseline = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(baseline.returncode, 0, baseline.stderr)
            self.assertNotIn("require_known_context", json.loads(baseline.stdout))
            for fmt in ("json", "markdown", "junit"):
                run = subprocess.run(args + ["--require-known-context", "--format", fmt], cwd=ROOT,
                                     capture_output=True, text=True)
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn("UNKNOWN_CONTEXT_SOURCE", run.stdout)
                if fmt != "json":
                    self.assertNotIn("private-unknown", run.stdout)
                if fmt == "junit":
                    self.assertEqual(ET.fromstring(run.stdout).get("failures"), "1")
                elif fmt == "markdown":
                    self.assertIn("| All visible evidence IDs known by cutoff | 35 |", run.stdout)
            ctx.write_text(json.dumps(self.clean))
            good = subprocess.run(args + ["--require-known-context"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(good.returncode, 0, good.stderr)
