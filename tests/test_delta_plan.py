"""Targeted plans include deleted and changed bitemporal boundaries."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from asof_guard import Corpus, ContractError, Query, capture_suite, grade_suite, plan_changes
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


class DeltaPlanTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / "examples/delta"
        self.old = json.loads((folder / "before.json").read_text())
        self.new = json.loads((folder / "after.json").read_text())

    def test_changed_and_removed_records_replay(self):
        old, new = Corpus.from_json(self.old), Corpus.from_json(self.new)
        with patch.object(Corpus, "decide", side_effect=AssertionError("gold evaluated")):
            report = plan_changes(old, new)
        self.assertEqual(report["added_source_ids"], ["refund-corrected"])
        self.assertEqual(report["removed_source_ids"], ["retired-notice"])
        self.assertEqual(report["modified_source_ids"], ["refund-old"])
        self.assertEqual(report["changed_facts"], ["notice_days", "refund_days"])
        plan = report["query_plan"]
        self.assertEqual(plan["corpus_sha256"], new.sha256)
        self.assertEqual(report["query_count"], 12)
        self.assertEqual({c["query"]["fact"] for c in plan["cases"]},
                         {"notice_days", "refund_days"})
        self.assertTrue(all(set(c) == {"query", "case_id"} for c in plan["cases"]))
        for data, passes in [(self.old, 10), (self.new, 12)]:
            observed = capture_suite(new, lambda q: retrieve(data, q, point_in_time=True),
                                     query_plan=plan)
            grade = grade_suite(new, observed, query_plan=plan)
            self.assertTrue(grade["coverage"]["complete"])
            self.assertEqual(grade["summary"]["passed"], passes)

    def test_cross_product_includes_mixed_old_new_boundaries(self):
        original = {"source_id":"x","fact":"value","value":1,
                    "effective_from":"2026-01-01","known_from":"2025-12-01"}
        changed = {**original, "effective_from":"2026-02-01", "known_from":"2026-01-15"}
        report = plan_changes(Corpus.from_json([original]), Corpus.from_json([changed]))
        self.assertEqual(report["query_count"], 16)
        queries = [c["query"] for c in report["query_plan"]["cases"]]
        self.assertIn({"fact":"value","effective_on":"2026-01-01","known_on":"2026-01-15"}, queries)
        self.assertIn({"fact":"value","effective_on":"2026-02-01","known_on":"2025-12-01"}, queries)
        with self.assertRaises(ContractError):
            plan_changes(Corpus.from_json([original]), Corpus.from_json([changed]), limit=15)

    def test_type_changes_fact_reassignment_and_empty_current(self):
        original = {"source_id":"x","fact":"a","value":1,
                    "effective_from":"0001-01-01","known_from":"0001-01-01"}
        old = Corpus.from_json([original])
        type_changed = plan_changes(old, Corpus.from_json([{**original,"value":True}]))
        self.assertEqual(type_changed["modified_source_ids"], ["x"])
        moved = plan_changes(old, Corpus.from_json([{**original,"fact":"b"}]))
        self.assertEqual(moved["changed_facts"], ["a","b"])
        self.assertEqual(moved["query_count"], 2)
        empty = Corpus([])
        deleted = plan_changes(old, empty)
        self.assertEqual(deleted["query_count"], 1)
        plan = deleted["query_plan"]
        obs = capture_suite(empty, lambda q: {"status":"abstain","source_ids":[]}, query_plan=plan)
        self.assertEqual(grade_suite(empty, obs, query_plan=plan)["summary"]["passed"], 1)

    def test_unchanged_no_plan_and_reordering(self):
        old = Corpus.from_json(self.old)
        report = plan_changes(old, Corpus.from_json(list(reversed(self.old))))
        self.assertEqual(report["query_count"], 0)
        self.assertIsNone(report["query_plan"])
        with self.assertRaises(ContractError):
            plan_changes(old, old, limit=True)

    def test_cli_exact_plan_and_fail_closed_limit(self):
        base = [sys.executable,"-m","asof_guard","delta-plan",
                "examples/delta/before.json","examples/delta/after.json"]
        result = subprocess.run(base + ["--plan-only"], cwd=ROOT, capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(len(json.loads(result.stdout)["cases"]),12)
        failed = subprocess.run(base + ["--limit","11"], cwd=ROOT, capture_output=True)
        self.assertEqual(failed.returncode,2)
        self.assertFalse(failed.stdout)
