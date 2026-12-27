"""Exercise the loopback model adapter without an actual model download."""
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from asof_guard import ContractError, Corpus, Query, grade_suite
from examples.local_llm_demo import (SMOKE, audit, candidates, capture, local_call, request_body)

ROOT=Path(__file__).resolve().parents[1]
RAW=json.loads((ROOT/"examples/corpus.json").read_text())


class LocalModelAdapterTests(unittest.TestCase):
    def test_prompt_has_no_gold_and_filter_changes_actual_card(self):
        q={"fact":"refund_days","effective_on":"2026-01-01","known_on":"2026-03-14"}
        early=candidates(RAW,q,"effective-only")
        corrected=candidates(RAW,q,"as-of")
        self.assertEqual(early[0]["source_id"],"refund-v1-closed")
        self.assertEqual(corrected[0]["source_id"],"refund-v1")
        self.assertEqual(early[0]["value"],corrected[0]["value"])
        prompt=request_body(RAW,q,"as-of","local")
        content=json.loads(prompt["messages"][1]["content"])
        self.assertEqual(set(content),{"query","retrieved_evidence"})
        self.assertEqual(content["query"],q)
        self.assertEqual(content["retrieved_evidence"],corrected)
        self.assertNotIn("expected",prompt["messages"][1]["content"])
        self.assertEqual(len(SMOKE),6)
        ids={c["case_id"] for c in Corpus.from_json(RAW).cases()}
        self.assertTrue(all(Query.from_dict({"fact":"refund_days","effective_on":e,
                                            "known_on":k}).case_id in ids for e,k in SMOKE))

    def test_local_call_preserves_exact_model_citation(self):
        content='{"status":"answer","value":30,"source_ids":["refund-v1-closed"]}'
        data={"choices":[{"finish_reason":"stop","message":{"content":content}}]}
        with patch("examples.local_llm_demo.build_opener") as opener:
            opener.return_value.open.return_value=io.BytesIO(json.dumps(data).encode())
            actual=local_call({"model":"local"},8097)
            request=opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url,"http://127.0.0.1:8097/v1/chat/completions")
            self.assertEqual(request.get_method(),"POST")
            self.assertEqual(actual["source_ids"],["refund-v1-closed"])

    def test_incomplete_invalid_and_duplicate_json_are_errors(self):
        for finish,content in [("length",'{"status":"abstain","value":null,"source_ids":[]}'),
                               ("stop","not JSON"),
                               ("stop",'{"status":"answer","status":"abstain","value":null,"source_ids":[]}')]:
            data={"choices":[{"finish_reason":finish,"message":{"content":content}}]}
            with self.subTest(finish=finish,content=content):
                with patch("examples.local_llm_demo.build_opener") as opener:
                    opener.return_value.open.return_value=io.BytesIO(json.dumps(data).encode())
                    with self.assertRaises(ContractError):
                        local_call({},8097)
        for invalid in (0,True,70000,"8097"):
            with self.assertRaises(ContractError):
                local_call({},invalid)

    def test_full_capture_grades_actual_card_responses(self):
        # Fake transport here only: use the supplied first card, never gold.
        def mock_model(body,port):
            cards=json.loads(body["messages"][1]["content"])["retrieved_evidence"]
            if not cards:
                return {"status":"abstain","value":None,"source_ids":[]}
            return {"status":"answer","value":cards[0]["value"],
                    "source_ids":[cards[0]["source_id"]]}
        with patch("examples.local_llm_demo.local_call",side_effect=mock_model) as call:
            result=capture(RAW,"as-of",8097,"local",full=True)
        self.assertEqual(call.call_count,36)
        report=grade_suite(Corpus.from_json(RAW),result,require_complete=True)
        self.assertTrue(report["coverage"]["complete"])
        self.assertEqual(report["summary"]["passed"],36)

    def test_audit_keeps_invalid_output_and_denominator(self):
        def completion(body,port):
            q=json.loads(body["messages"][1]["content"])["query"]
            if q["known_on"]=="2025-11-30":
                return {"finish_reason":"stop","content":"invalid output"}
            cards=json.loads(body["messages"][1]["content"])["retrieved_evidence"]
            return {"finish_reason":"stop","content":json.dumps(
                {"status":"answer","value":cards[0]["value"],"source_ids":[cards[0]["source_id"]]})}
        with patch("examples.local_llm_demo.local_completion",side_effect=completion):
            result=audit(RAW,"as-of",8097,"local")
        self.assertEqual(result["summary"],{"attempted":6,"valid":5,"invalid":1,
                                           "passed":5,"value_correct":5,"evidence_correct":5})
        self.assertIsNone(result["results"][0]["grade"])
        self.assertEqual(result["results"][0]["completion"]["content"],"invalid output")
        self.assertEqual(result["results"][0]["error"],"INVALID_MODEL_RESPONSE")

    def test_recorded_real_model_audit_regrades_without_model(self):
        from examples.verify_local_audit import verify
        expected={"as-of":(6,2,4,1),"effective-only":(6,2,4,0)}
        for mode,counts in expected.items():
            data=json.loads((ROOT/"examples/local_model_audit"/f"{mode}.json").read_text())
            summary=verify(data,RAW)
            self.assertEqual(tuple(summary[k] for k in ("attempted","valid","invalid","passed")),counts)
