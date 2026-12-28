"""Explain actual citations without changing the evaluator's grade."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from asof_guard import Corpus, ContractError, Query, explain_response, grade
from asof_guard.explain import render_explanation
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


class ExplainTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.rows)
        self.query = Query.from_dict(json.loads((ROOT / "examples/query.json").read_text()))

    def test_future_citation_same_value(self):
        wrong = {"status": "answer", "value": 30, "source_ids": ["refund-v1-closed"]}
        report = explain_response(self.corpus, self.query, wrong)
        self.assertEqual(report["grade"], grade(self.corpus, self.query, wrong))
        self.assertTrue(report["grade"]["value_ok"])
        self.assertFalse(report["grade"]["evidence_ok"])
        citation = report["citations"][0]
        self.assertEqual(citation["issues"], ["FUTURE_KNOWLEDGE"])
        self.assertFalse(citation["eligible"])
        self.assertEqual(citation["record"]["known_from"], "2026-03-15")
        self.assertNotIn("value", citation["record"])
        self.assertIn("Knowledge interval: [2026-03-15, unbounded)", render_explanation(report))

    def test_per_id_order_unknown_wrong_fact_duplicate_and_expiry(self):
        foreign = {**self.rows[0], "source_id": "foreign", "fact": "other"}
        corpus = Corpus.from_json([*self.rows, foreign])
        q = Query.from_dict({"fact": "refund_days", "effective_on": "2026-07-01",
                             "known_on": "2026-06-01"})
        ids = ["refund-v1", "foreign", "invented\nline", "refund-v2-closed", "refund-v3", "refund-v3"]
        observed = {"status": "answer", "value": 14, "source_ids": ids}
        report = explain_response(corpus, q, observed)
        self.assertEqual([x["source_id"] for x in report["citations"]], ids)
        self.assertEqual(report["citations"][0]["issues"], ["SUPERSEDED_KNOWLEDGE"])
        self.assertEqual(report["citations"][1]["issues"], ["WRONG_FACT"])
        self.assertEqual(report["citations"][2]["issues"], ["UNKNOWN_CITATION"])
        self.assertIsNone(report["citations"][2]["record"])
        self.assertEqual(report["citations"][3]["issues"], ["EXPIRED_EFFECTIVE_VERSION"])
        self.assertTrue(report["citations"][4]["eligible"])
        self.assertTrue(report["citations"][4]["duplicate"])
        self.assertTrue(report["citations"][5]["duplicate"])
        self.assertIn("DUPLICATE_CITATION", report["grade"]["issues"])
        self.assertIn('"invented\\nline"', render_explanation(report))

    def test_eligible_is_not_same_as_correct_answer(self):
        corpus = Corpus.from_json([*self.rows, {**self.rows[0], "source_id": "overlap"}])
        observed = {"status": "answer", "value": 30, "source_ids": ["refund-v1"]}
        report = explain_response(corpus, self.query, observed)
        self.assertTrue(report["citations"][0]["eligible"])
        self.assertEqual(report["grade"]["expected"]["reason"], "AMBIGUOUS_SOURCE")
        self.assertFalse(report["grade"]["passed"])
        abstain = explain_response(corpus, self.query, {"status": "abstain", "source_ids": []})
        self.assertTrue(abstain["grade"]["passed"])
        self.assertEqual(abstain["citations"], [])
        with self.assertRaises(ContractError):
            explain_response(corpus, self.query, {"status": "answer", "source_ids": []})

    def test_archive_replay_grade_parity(self):
        rows = json.loads((ROOT / "examples/pep719/corpus.json").read_text())
        corpus = Corpus.from_json(rows)
        for point_in_time in (False, True):
            passed = 0
            for case in corpus.query_cases():
                observed = retrieve(rows, case["query"], point_in_time=point_in_time)
                query = Query.from_dict(case["query"])
                report = explain_response(corpus, query, observed)
                self.assertEqual(report["grade"], grade(corpus, query, observed))
                self.assertEqual(report["case_id"], case["case_id"])
                passed += report["grade"]["passed"]
                for citation in report["citations"]:
                    if observed["status"] == "answer":
                        self.assertTrue(set(citation["issues"]).issubset(report["grade"]["issues"]))
            self.assertEqual(passed, 132 if point_in_time else 72)

    def test_cli_text_and_json(self):
        base = [sys.executable, "-m", "asof_guard", "explain",
                "examples/corpus.json", "examples/query.json"]
        for path, rc in [("examples/wrong.json", 1), ("examples/correct.json", 0)]:
            text = subprocess.run(base + [path], cwd=ROOT, capture_output=True)
            data = subprocess.run(base + [path, "--format", "json"], cwd=ROOT, capture_output=True)
            self.assertEqual(text.returncode, rc, text.stderr)
            self.assertEqual(data.returncode, rc, data.stderr)
            self.assertEqual(json.loads(data.stdout)["grade"]["passed"], rc == 0)
            self.assertIn(b"Knowledge interval:", text.stdout)
