"""Real OpenTelemetry exporter and fail-closed same-run trace join."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from asof_guard import ContractError, Corpus, grade_context_suite
from examples.otel_context_demo import (SPAN_NAME, capture_spans, contexts_from_spans,
                                        replay, span_attributes)

ROOT=Path(__file__).resolve().parents[1]
ONE="1"*32
OTHER="2"*32


def has_sdk():
    try:
        return importlib.util.find_spec("opentelemetry.sdk") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(has_sdk(),"optional OpenTelemetry SDK")
class OtelContextDemoTests(unittest.TestCase):
    def test_actual_exported_contexts_are_order_independent(self):
        with patch("socket.socket.connect",side_effect=AssertionError("network disabled")):
            for path,total,latest in [("examples/corpus.json",36,20),
                                      ("examples/pep719/corpus.json",132,84)]:
                rows=json.loads((ROOT/path).read_text())
                result=replay(rows)
                self.assertEqual(result["eligible"]["exported_spans"],total)
                self.assertEqual(result["eligible"]["passed"],total)
                self.assertEqual(result["latest"]["base_passed"],total)
                self.assertEqual(result["latest"]["passed"],latest)
                self.assertTrue(result["cross_run_pair_refused"])
                self.assertTrue(result["eligible"]["matched_capture_id"])
                self.assertTrue(result["latest"]["matched_capture_id"])

    def test_missing_duplicate_and_mixed_run(self):
        rows=json.loads((ROOT/"examples/corpus.json").read_text())
        corpus=Corpus.from_json(rows)
        obs,spans=capture_spans(rows,corrected=True,run_id=ONE)
        self.assertTrue(grade_context_suite(corpus,obs,contexts_from_spans(corpus,spans,run_id=ONE),require_capture_id=True)["all_passed"])
        report=grade_context_suite(corpus,obs,contexts_from_spans(corpus,spans[:-1],run_id=ONE))
        self.assertFalse(report["all_passed"])
        self.assertEqual(report["context_coverage"]["covered"],35)
        for collection,run in [(spans,OTHER),(spans+[spans[0]],ONE)]:
            with self.assertRaises(ContractError):
                contexts_from_spans(corpus,collection,run_id=run)

    def test_valid_trace_export_with_wrong_answers_refuses_join(self):
        rows=json.loads((ROOT/"examples/corpus.json").read_text())
        corpus=Corpus.from_json(rows)
        observations,spans=capture_spans(rows,corrected=True)
        other,other_spans=capture_spans(rows,corrected=True)
        self.assertNotEqual(observations["capture_id"],other["capture_id"])
        self.assertEqual(observations["observations"],other["observations"])
        contexts=contexts_from_spans(corpus,spans,run_id=observations["capture_id"])
        wrong=contexts_from_spans(corpus,other_spans,run_id=other["capture_id"])
        self.assertEqual(contexts["contexts"],wrong["contexts"])
        self.assertTrue(grade_context_suite(corpus,other,wrong,require_capture_id=True)["all_passed"])
        for strict in (False,True):
            with self.assertRaises(ContractError):
                grade_context_suite(corpus,observations,wrong,require_capture_id=strict)

    def test_sdk_dropped_or_altered_attributes_refuse(self):
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider,SpanLimits
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
        from opentelemetry.sdk.trace.sampling import ALWAYS_ON
        rows=json.loads((ROOT/"examples/corpus.json").read_text())
        corpus=Corpus.from_json(rows)
        query=corpus.query_cases()[0]["query"]
        attrs=span_attributes(corpus,query,ONE,["source-test"])
        for limit,data in [(4,attrs),(128,{**attrs,"asof_guard.context_ids":["altered"]}),
                           (128,{**attrs,"asof_guard.context_ids":"source-test"})]:
            exporter=InMemorySpanExporter()
            provider=TracerProvider(sampler=ALWAYS_ON,resource=Resource({}),
                                    span_limits=SpanLimits(max_attributes=limit),shutdown_on_exit=False)
            provider.add_span_processor(SimpleSpanProcessor(exporter))
            try:
                tracer=provider.get_tracer("asof-test")
                with tracer.start_as_current_span(SPAN_NAME,attributes=data):
                    pass
                with self.assertRaises(ContractError):
                    contexts_from_spans(corpus,exporter.get_finished_spans(),run_id=ONE)
            finally:
                provider.shutdown()
