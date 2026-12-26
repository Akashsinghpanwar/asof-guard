import json
from pathlib import Path
import unittest

from asof_guard import CaptureError, ContractError, Corpus, capture_suite, grade_suite
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.rows)

    def test_complete_callback_no_oracle(self):
        seen = []
        def respond(q):
            self.assertEqual(set(q), {"fact", "effective_on", "known_on"})
            seen.append(q)
            return retrieve(self.rows, q, point_in_time=True)
        captured = capture_suite(self.corpus, respond)
        self.assertEqual(len(seen), 36)
        report = grade_suite(self.corpus, captured, require_complete=True)
        self.assertEqual(report["summary"]["passed"], 36)
        self.assertTrue(report["coverage"]["complete"])

    def test_preflight_limit_empty_and_noncallable(self):
        calls = []
        def respond(q):
            calls.append(q)
            return {"status":"abstain", "source_ids":[]}
        for corpus, limit in [(self.corpus, 1), (self.corpus, 0), (Corpus([]), 10000)]:
            with self.assertRaises(ContractError):
                capture_suite(corpus, respond, limit=limit)
        with self.assertRaises(ContractError):
            capture_suite(self.corpus, None)
        self.assertEqual(calls, [])

    def test_callback_query_mutation_does_not_change_identity(self):
        def respond(q):
            response = retrieve(self.rows, q, point_in_time=True)
            q.clear()
            return response
        captured = capture_suite(self.corpus, respond)
        self.assertTrue(grade_suite(self.corpus, captured, require_complete=True)["coverage"]["complete"])

    def test_returned_lists_not_shared(self):
        reused = {"status":"answer", "value":30, "source_ids":[]}
        calls = []
        def respond(q):
            reused["source_ids"][:] = [f"source-{len(calls)}"]
            calls.append(q)
            return reused
        capture = capture_suite(self.corpus, respond)
        reused["source_ids"].clear()
        self.assertEqual([r["response"]["source_ids"] for r in capture["observations"]],
                         [[f"source-{i}"] for i in range(36)])

    def test_callback_exception_stops_no_retry(self):
        calls = []
        def respond(q):
            calls.append(q)
            raise RuntimeError("private upstream error")
        with self.assertRaises(CaptureError) as cm:
            capture_suite(self.corpus, respond)
        self.assertEqual(cm.exception.reason, "CALL_FAILED")
        self.assertEqual(cm.exception.case_id, self.corpus.cases()[0]["case_id"])
        self.assertNotIn("private upstream error", str(cm.exception))
        self.assertEqual(len(calls), 1)

    def test_malformed_response_stops(self):
        for response in [None, {}, {"status":"answer","source_ids":[]},
                         {"status":"abstain","source_ids":"not an array"},
                         {"status":"abstain","source_ids":[],"value":1}]:
            with self.subTest(response=response), self.assertRaises(CaptureError) as cm:
                capture_suite(self.corpus, lambda q: response)
            self.assertEqual(cm.exception.reason, "INVALID_RESPONSE")

    def test_bad_citations_preserved_for_grading(self):
        captured = capture_suite(self.corpus, lambda q: {"status":"answer","value":30,"source_ids":["invented","invented"]})
        report = grade_suite(self.corpus, captured, require_complete=True)
        self.assertTrue(report["coverage"]["complete"])
        self.assertEqual(report["summary"]["passed"], 0)
        self.assertTrue(all("UNKNOWN_CITATION" in row["issues"] for row in report["results"]))
