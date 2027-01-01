"""Optional actual DeepEval integration, no judge or external service."""
import asyncio
import importlib.util
import unittest

@unittest.skipUnless(importlib.util.find_spec("deepeval"), "optional DeepEval SDK")
class TestDeepEvalRecipe(unittest.TestCase):
    def test_complete_replay(self):
        from examples.deepeval_recipe.demo import replay
        for mode, strict in (("clean", 36), ("future", 6)):
            with self.subTest(mode=mode):
                result = replay(mode)
                self.assertEqual(result["total"], 36)
                self.assertEqual(result["membership"], 36)
                self.assertEqual(result["strict"], strict)
                self.assertEqual(result["suite_strict"], strict)
                self.assertTrue(result["coverage_complete"])
                self.assertEqual(result["complete_suite_passed"], strict == 36)

    def test_invalid_and_async_capture(self):
        from examples.deepeval_recipe.demo import AsOfEvidenceMetric, capture_cases, LLMTestCase
        corpus, plan, cases, _, _ = capture_cases("clean")
        chosen = next(i for i, case in enumerate(cases) if case.retrieval_context)
        query = plan["cases"][chosen]["query"]
        valid = cases[chosen]
        metric = AsOfEvidenceMetric(corpus, query)
        self.assertEqual(asyncio.run(metric.a_measure(valid)), 1)
        self.assertTrue(metric.is_successful())
        for name, cid, response, context in (
            ("wrong case", "wrong", valid.actual_output, valid.retrieval_context),
            ("missing capture", valid.input, valid.actual_output, None),
            ("missing citation", valid.input, valid.actual_output, []),
            ("duplicate field", valid.input, '{"status":"answer","status":"abstain","source_ids":[]}', []),
            ("duplicate context", valid.input, valid.actual_output, valid.retrieval_context * 2),
            ("unknown id", valid.input, valid.actual_output, valid.retrieval_context + ["not-catalogued"]),
        ):
            with self.subTest(name=name):
                raw = LLMTestCase(input=cid, actual_output=response, retrieval_context=context)
                self.assertEqual(metric.measure(raw), 0)
                self.assertFalse(metric.is_successful())
                self.assertNotIn(valid.retrieval_context[0], metric.reason)
        self.assertEqual(metric.measure(valid), 1)  # no stale failure state

    def test_missing_case_cannot_be_hidden_by_per_case_metric(self):
        from examples.deepeval_recipe.demo import capture_cases
        from asof_guard import grade_context_suite
        corpus, plan, _, obs, ctx = capture_cases("clean")
        obs["observations"].pop()
        ctx["contexts"].pop()
        report = grade_context_suite(corpus, obs, ctx, query_plan=plan,
                                     require_known_context=True, require_capture_id=True)
        self.assertFalse(report["all_passed"])
        self.assertFalse(report["observation_coverage"]["complete"])
        self.assertFalse(report["context_coverage"]["complete"])
        self.assertEqual(report["summary"]["passed"], 35)

    def test_actual_deepeval_assert_test_in_sync_and_async_modes(self):
        from examples.deepeval_recipe.demo import capture_cases, AsOfEvidenceMetric
        from deepeval import assert_test
        corpus, plan, baseline, _, _ = capture_cases("clean")
        _, _, bad, _, _ = capture_cases("future")
        index = next(i for i, case in enumerate(bad)
                     if case.retrieval_context != baseline[i].retrieval_context
                     and baseline[i].retrieval_context)
        query = plan["cases"][index]["query"]
        for run_async in (False, True):
            with self.subTest(run_async=run_async):
                assert_test(baseline[index], [AsOfEvidenceMetric(corpus, query)], run_async=run_async)
                with self.assertRaises(AssertionError):
                    assert_test(bad[index], [AsOfEvidenceMetric(corpus, query)], run_async=run_async)
