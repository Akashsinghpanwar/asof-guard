"""SDK numbers must be JSON-serializable at the interpreter's active limit."""
import asyncio
import json
import sys
import unittest

from asof_guard import (CaptureError, ContractError, Corpus, Query, Record,
                        capture_context_suite, capture_context_suite_async,
                        capture_suite, capture_suite_async, grade, grade_suite,
                        make_query_plan)


@unittest.skipUnless(hasattr(sys, "get_int_max_str_digits"),
                     "Python runtime has no integer digit limit")
class ScalarSerializationTests(unittest.TestCase):
    def setUp(self):
        original_limit = sys.get_int_max_str_digits()
        self.addCleanup(sys.set_int_max_str_digits, original_limit)
        sys.set_int_max_str_digits(640)
        self.too_large = 10**640
        self.allowed = 10**639
        self.row = {"source_id": "r1", "fact": "quantity", "value": 7,
                    "effective_from": "2026-01-01", "known_from": "2026-01-01"}
        self.corpus = Corpus.from_json([self.row])
        self.query = {"fact": "quantity", "effective_on": "2026-01-02",
                      "known_on": "2026-01-02"}
        self.plan = make_query_plan(self.corpus, [self.query])

    def response(self, value):
        return {"status": "answer", "source_ids": ["r1"], "value": value}

    def test_records_and_corpus_refuse_unserializable_integer(self):
        for factory in (lambda row: Record.from_dict(row),
                        lambda row: Corpus.from_json([row])):
            for value in (self.too_large, -self.too_large):
                with self.subTest(factory=factory.__name__, negative=value < 0):
                    with self.assertRaisesRegex(ContractError, "integer cannot be serialized as JSON"):
                        factory({**self.row, "value": value})

    def test_direct_grade_refuses_before_comparison_even_if_expected_abstention(self):
        for query in (self.query, {**self.query, "fact": "missing"}):
            for value in (self.too_large, -self.too_large):
                with self.subTest(fact=query["fact"], negative=value < 0):
                    with self.assertRaisesRegex(ContractError, "integer cannot be serialized as JSON"):
                        grade(self.corpus, Query.from_dict(query), self.response(value))

    def test_capture_rejects_instead_of_returning_unserializable_observation(self):
        for sync, asynchronous, contextual in (
                (capture_suite, capture_suite_async, False),
                (capture_context_suite, capture_context_suite_async, True)):
            def callback(_):
                response = self.response(self.too_large)
                return {"response": response, "context_source_ids": ["r1"]} if contextual else response
            async def async_callback(query):
                return callback(query)
            for function, responder, async_mode in ((sync, callback, False),
                                                       (asynchronous, async_callback, True)):
                with self.subTest(function=function.__name__):
                    with self.assertRaises(CaptureError) as caught:
                        result = function(self.corpus, responder, query_plan=self.plan)
                        if async_mode:
                            asyncio.run(result)
                    self.assertEqual(caught.exception.reason, "INVALID_RESPONSE")
                    self.assertEqual(caught.exception.case_id, self.plan["cases"][0]["case_id"])

    def test_boundary_integer_retains_exact_value(self):
        for value in (self.allowed, -self.allowed):
            with self.subTest(negative=value < 0):
                corpus = Corpus.from_json([{**self.row, "value": value}])
                plan = make_query_plan(corpus, [self.query])
                raw = capture_suite(corpus, lambda _: self.response(value), query_plan=plan)
                restored = json.loads(json.dumps(raw))
                self.assertEqual(restored["observations"][0]["response"]["value"], value)
                self.assertEqual(grade_suite(corpus, restored, query_plan=plan)["summary"]["passed"], 1)

    def test_disabled_runtime_digit_limit_does_not_impose_arbitrary_asof_limit(self):
        sys.set_int_max_str_digits(0)
        corpus = Corpus.from_json([{**self.row, "value": self.too_large}])
        self.assertTrue(grade(corpus, Query.from_dict(self.query), self.response(self.too_large))["passed"])
