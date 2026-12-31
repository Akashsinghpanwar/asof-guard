"""Strict offline Chat Completions Batch import with endpoint-bound identity."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from asof_guard import (Corpus, ContractError, assemble_context_batch, assemble_openai_batch,
                        grade_context_suite, grade_suite, make_query_plan, openai_batch_plan)
from asof_guard.demo import retrieve
from examples.openai_batch_context_demo import generate, RUN_ID
from test_openai_batch import output as responses_output

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "examples/corpus.json").read_text())
ENDPOINT = "chat-completions"
TAG = "a" * 32


def row(custom_id, answer):
    return {"custom_id": custom_id, "error": None,
            "response": {"status_code": 200,
                         "body": {"object": "chat.completion", "id": "chatcmpl_fixture",
                                  "model": "offline-fixture", "created": 0,
                                  "choices": [{"index": 0,"finish_reason": "stop",
                                               "message": {"role": "assistant",
                                                           "content": json.dumps(answer)}}]}}}


class ChatBatchTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus.from_json(RAW)
        self.plan = openai_batch_plan(self.corpus, run_id="chat", endpoint=ENDPOINT,
                                      capture_id=TAG)
        self.rows = [row(c["custom_id"], retrieve(RAW, c["query"], point_in_time=True))
                     for c in reversed(self.plan["cases"])]

    def assemble(self, rows, **kwargs):
        options = {"run_id": "chat", "endpoint": ENDPOINT, "capture_id": TAG, **kwargs}
        return assemble_openai_batch(self.corpus, map(json.dumps, rows), **options)

    def test_no_gold_and_exact_scope_with_shuffled_rows(self):
        with patch.object(Corpus, "decide", side_effect=AssertionError("oracle used")):
            self.assertEqual(openai_batch_plan(self.corpus, run_id="chat", endpoint=ENDPOINT,
                                               capture_id=TAG), self.plan)
            observations = self.assemble(self.rows)
        self.assertEqual(self.plan["endpoint"], ENDPOINT)
        self.assertTrue(all(set(c) == {"case_id","query","custom_id"} for c in self.plan["cases"]))
        self.assertEqual(observations["capture_id"], TAG)
        self.assertEqual(grade_suite(self.corpus, observations, require_complete=True)["summary"]["passed"], 36)
        partial = self.assemble(self.rows[:-1])
        self.assertFalse(grade_suite(self.corpus, partial, require_complete=True)["coverage"]["complete"])
        self.assertEqual(len(partial["observations"]),35)
        with self.assertRaises(ContractError):
            self.assemble(self.rows + self.rows[:1])

    def test_endpoint_run_capture_and_query_scope_bound(self):
        response_plan = openai_batch_plan(self.corpus, run_id="chat", capture_id=TAG)
        duplicate = openai_batch_plan(self.corpus, run_id="chat", endpoint=ENDPOINT, capture_id=None)
        self.assertTrue({c["custom_id"] for c in self.plan["cases"]}.isdisjoint(
                        c["custom_id"] for c in response_plan["cases"]))
        self.assertTrue({c["custom_id"] for c in self.plan["cases"]}.isdisjoint(
                        c["custom_id"] for c in duplicate["cases"]))
        for flags in ({"endpoint":"responses"}, {"capture_id":"b"*32}, {"capture_id":None},
                      {"run_id":"different"}, {"query_plan":make_query_plan(self.corpus,[self.plan["cases"][0]["query"]])}):
            with self.subTest(flags=flags), self.assertRaises(ContractError):
                self.assemble(self.rows[:1], **flags)
        # Replacing the ID with a correct endpoint ID must not bypass body validation.
        case = self.plan["cases"][0]
        with self.assertRaises(ContractError):
            self.assemble([responses_output(case["custom_id"],
                retrieve(RAW,case["query"],point_in_time=True))])
        for invalid in (None, True, "chat", "/v1/chat/completions", []):
            with self.subTest(endpoint=invalid), self.assertRaises(ContractError):
                openai_batch_plan(self.corpus, run_id="chat", endpoint=invalid)

    def test_invalid_body_or_message_never_becomes_abstention(self):
        cases = []
        def mutated(parent, key, value):
            r=deepcopy(self.rows[0]); obj=r
            for part in parent:
                obj=obj[part]
            obj[key]=value
            cases.append(r)
        body=("response","body")
        choice=body+("choices",0)
        message=choice+("message",)
        for key,value in [("object","chat.completion.chunk"),("choices",[]),
                          ("choices",None),("error",{"code":"failed"}),
                          ("choices",[self.rows[0]["response"]["body"]["choices"][0]]*2)]:
            mutated(body,key,value)
        for key,value in [("finish_reason","length"),("finish_reason","content_filter"),
                          ("finish_reason","tool_calls"),("finish_reason",None),
                          ("index",True),("index",1)]:
            mutated(choice,key,value)
        for key,value in [("role","user"),("content",None),("content",[]),("content","not JSON"),
                          ("content",'{"status":"abstain","status":"answer"}'),
                          ("content",'{"status":"answer","value":NaN,"source_ids":[]}'),
                          ("refusal","PRIVATE"),("tool_calls",[{"id":"PRIVATE"}]),
                          ("function_call",{}),("audio",{"id":"PRIVATE"})]:
            mutated(message,key,value)
        mutated(("response",),"status_code",429)
        mutated((),"error",{"code":"expired"})
        for bad in cases:
            with self.subTest(bad=bad), self.assertRaisesRegex(ContractError,"OpenAI batch line 2") as err:
                self.assemble([self.rows[1],bad])
            self.assertNotIn("PRIVATE",str(err.exception))

    def test_unbound_chat_errors_redact_duplicate_key_names(self):
        with self.assertRaises(ContractError) as err:
            assemble_openai_batch(self.corpus, ['{"PRIVATE":1,"PRIVATE":2}'],
                                  run_id="chat", endpoint=ENDPOINT)
        self.assertNotIn("PRIVATE",str(err.exception))
        self.assertTrue(err.exception.__suppress_context__)

    def test_archive_and_refund_context_replay_both_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for fixture,count,leaked in (("refund",36,6),("pep719",132,24)):
                for contaminated in (False,True):
                    p=Path(tmp)/f"{fixture}-{contaminated}"
                    tag=generate(p,fixture=fixture,contaminated=contaminated,endpoint=ENDPOINT)
                    corpus=Corpus.from_json(json.loads((p/"corpus.json").read_text()))
                    plan=json.loads((p/"batch-plan.json").read_text())
                    by_custom={c["custom_id"]:c["case_id"] for c in plan["cases"]}
                    rendered=map(json.loads,(p/"rendered-inputs.jsonl").read_text().splitlines())
                    logged={r["case_id"]:r["source_ids"] for r in map(json.loads,(p/"context-rows.jsonl").read_text().splitlines())}
                    self.assertEqual({by_custom[r["custom_id"]]:[c["source_id"] for c in json.loads(r["input"])["evidence"]]
                                      for r in rendered},logged)
                    obs=assemble_openai_batch(corpus,(p/"provider-output.jsonl").read_text().splitlines(),
                                              run_id=RUN_ID,capture_id=tag,endpoint=ENDPOINT)
                    ctx=assemble_context_batch(corpus,(p/"context-rows.jsonl").read_text().splitlines(),capture_id=tag)
                    report=grade_context_suite(corpus,obs,ctx,require_known_context=True,require_capture_id=True)
                    self.assertEqual(report["summary"]["base_passed"],count)
                    self.assertEqual(report["summary"]["citations_in_context"],count)
                    self.assertEqual(report["summary"]["passed"],leaked if contaminated else count)
                    self.assertEqual(report["all_passed"],not contaminated)

    def test_cli_roundtrip_refuses_wrong_endpoint_or_invalid_row_without_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"out.jsonl"
            path.write_text("\n".join(map(json.dumps,self.rows))+"\n")
            base=[sys.executable,"-m","asof_guard"]
            common=["--run-id","chat","--capture-id",TAG]
            planned=subprocess.run(base+["openai-batch-plan","examples/corpus.json",*common,"--endpoint",ENDPOINT],
                                   cwd=ROOT,capture_output=True)
            self.assertEqual(planned.returncode,0,planned.stderr)
            self.assertEqual(json.loads(planned.stdout),self.plan)
            cmd=base+["openai-batch-import","examples/corpus.json",str(path),*common]
            success=subprocess.run(cmd+["--endpoint",ENDPOINT],cwd=ROOT,capture_output=True)
            self.assertEqual(success.returncode,0,success.stderr)
            self.assertEqual(json.loads(success.stdout),self.assemble(self.rows))
            wrong=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual((wrong.returncode,wrong.stdout),(2,b""))
            with path.open("a") as stream:
                stream.write(json.dumps(self.rows[0])+"\n")
            bad=subprocess.run(cmd+["--endpoint",ENDPOINT],cwd=ROOT,capture_output=True)
            self.assertEqual((bad.returncode,bad.stdout),(2,b""))
