"""Run IDs reject mismatched answer/context files before grading."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from asof_guard import (Corpus, ContractError, capture_suite, capture_suite_async,
                       capture_context_suite, capture_context_suite_async,
                       grade_context_suite, grade_suite, compare_context_suites, compare_suites,
                       context_junit_xml, context_markdown_summary,
                       context_comparison_junit_xml, context_comparison_markdown_summary)
from examples.retrieval_demo import retrieve

ROOT=Path(__file__).resolve().parents[1]
RAW=json.loads((ROOT/"examples/corpus.json").read_text())
A="a"*32
B="b"*32


def respond(q):
    return {"response":retrieve(RAW,q,point_in_time=True),
            "context_source_ids":retrieve(RAW,q,point_in_time=True)["source_ids"]}


class CaptureIdentityTests(unittest.TestCase):
    def setUp(self):
        self.corpus=Corpus.from_json(RAW)
        self.obs,self.ctx=capture_context_suite(self.corpus,respond,capture_id=A)
        self.other,self.other_ctx=capture_context_suite(self.corpus,respond,capture_id=B)

    def test_same_results_different_run_ids_cannot_be_mixed(self):
        self.assertEqual(self.obs["observations"],self.other["observations"])
        self.assertEqual(self.ctx["contexts"],self.other_ctx["contexts"])
        self.assertTrue(grade_suite(self.corpus,self.obs,require_complete=True)["coverage"]["complete"])
        report=grade_context_suite(self.corpus,self.obs,self.ctx,require_capture_id=True)
        self.assertTrue(report["all_passed"])
        self.assertTrue(report["matched_capture_id"])
        for option in (False,True):
            with self.assertRaises(ContractError):
                grade_context_suite(self.corpus,self.obs,self.other_ctx,require_capture_id=option)
        for serialized in (context_junit_xml(report),context_markdown_summary(report),json.dumps(report)):
            self.assertNotIn(A,serialized)

    def test_legacy_pairs_and_incomplete_identity_fail_closed(self):
        obs,ctx=capture_context_suite(self.corpus,respond)
        self.assertTrue(grade_context_suite(self.corpus,obs,ctx)["all_passed"])
        for a,b in ((self.obs,ctx),(obs,self.ctx)):
            with self.assertRaises(ContractError):
                grade_context_suite(self.corpus,a,b)
        with self.assertRaises(ContractError):
            grade_context_suite(self.corpus,obs,ctx,require_capture_id=True)
        for value in (None,True,123,"","x"*32,"A"*32,"private-run-secret"):
            with self.subTest(value=value),self.assertRaises(ContractError) as err:
                grade_context_suite(self.corpus,self.obs,{**self.ctx,"capture_id":value})
            self.assertNotIn("private-run-secret",str(err.exception))
        with self.assertRaises(ContractError):
            grade_context_suite(self.corpus,self.obs,self.ctx,require_capture_id="true")
        calls=[]
        with self.assertRaises(ContractError):
            capture_context_suite(self.corpus,lambda q:calls.append(q),capture_id="invalid")
        self.assertFalse(calls)

    def test_async_binding_and_preflight(self):
        calls=[]
        async def callback(q):
            calls.append(q)
            return respond(q)
        with self.assertRaises(ContractError):
            asyncio.run(capture_context_suite_async(self.corpus,callback,capture_id="invalid"))
        self.assertFalse(calls)
        obs,ctx=asyncio.run(capture_context_suite_async(self.corpus,callback,max_concurrency=3,capture_id=A))
        self.assertEqual((obs,ctx),(self.obs,self.ctx))
        self.assertEqual(len(calls),36)

    def test_independent_answer_capture_can_bind_actual_external_trace(self):
        calls=[]
        def callback(q):
            calls.append(q)
            return respond(q)["response"]
        async def async_callback(q):
            return callback(q)
        with self.assertRaises(ContractError):
            capture_suite(self.corpus,callback,capture_id="invalid")
        with self.assertRaises(ContractError):
            asyncio.run(capture_suite_async(self.corpus,async_callback,capture_id="invalid"))
        self.assertFalse(calls)
        sync=capture_suite(self.corpus,callback,capture_id=A)
        async_=asyncio.run(capture_suite_async(self.corpus,async_callback,capture_id=A,max_concurrency=3))
        self.assertEqual(sync,self.obs)
        self.assertEqual(async_,self.obs)
        self.assertTrue(grade_context_suite(self.corpus,sync,self.ctx,require_capture_id=True)["all_passed"])
        with self.assertRaises(ContractError):
            grade_context_suite(self.corpus,async_,self.other_ctx,require_capture_id=True)
        self.assertNotIn("capture_id",capture_suite(self.corpus,callback))

    def test_paired_reports_bound_per_side_not_cross_side(self):
        report=compare_context_suites(self.corpus,self.obs,self.ctx,self.other,self.other_ctx,
                                      require_capture_id=True,require_known_context=True)
        self.assertTrue(report["no_regressions"])
        self.assertEqual(report["matched_capture_ids"],{"baseline":True,"candidate":True})
        for serialized in (context_comparison_junit_xml(report),context_comparison_markdown_summary(report),
                           json.dumps(report)):
            self.assertNotIn(A,serialized)
            self.assertNotIn(B,serialized)
        with self.assertRaises(ContractError):
            compare_context_suites(self.corpus,self.obs,self.other_ctx,self.other,self.ctx)
        legacy_obs,legacy_ctx=capture_context_suite(self.corpus,respond)
        with self.assertRaises(ContractError):
            compare_context_suites(self.corpus,self.obs,self.ctx,legacy_obs,legacy_ctx,require_capture_id=True)
        mixed=compare_context_suites(self.corpus,self.obs,self.ctx,legacy_obs,legacy_ctx)
        self.assertEqual(mixed["matched_capture_ids"],{"baseline":True,"candidate":False})

    def test_identical_tagged_baseline_and_candidate_refused(self):
        # Identical results from distinct acquisitions are valid, but recycling
        # a single acquisition cannot establish a regression-free new run.
        self.assertTrue(compare_suites(self.corpus, self.obs, self.other)["no_regressions"])
        with self.assertRaisesRegex(ContractError, "use distinct acquisitions") as err:
            compare_suites(self.corpus, self.obs, deepcopy(self.obs))
        self.assertNotIn(A, str(err.exception))
        for strict in (False, True):
            with self.assertRaisesRegex(ContractError, "use distinct acquisitions") as err:
                compare_context_suites(self.corpus, self.obs, self.ctx,
                                       deepcopy(self.obs), deepcopy(self.ctx),
                                       require_capture_id=strict)
            self.assertNotIn(A, str(err.exception))

    def test_cli_and_action_refuse_replayed_baseline(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name, obj in (("corpus.json", RAW), ("obs.json", self.obs), ("ctx.json", self.ctx)):
                (d/name).write_text(json.dumps(obj))
            for fmt in ("json", "junit", "markdown"):
                args = [sys.executable, "-m", "asof_guard", "compare-context", str(d/"corpus.json"),
                        str(d/"obs.json"), str(d/"ctx.json"), str(d/"obs.json"), str(d/"ctx.json"),
                        "--require-capture-id", "--format", fmt]
                proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertEqual(proc.stdout, "")
                self.assertIn("use distinct acquisitions", proc.stderr)
                self.assertNotIn(A, proc.stderr)
            env = {**os.environ, "GITHUB_WORKSPACE": tmp, "ASOF_CORPUS": "corpus.json",
                   "ASOF_OBSERVATIONS": "obs.json", "ASOF_CONTEXTS": "ctx.json",
                   "ASOF_BASELINE": "obs.json", "ASOF_BASELINE_CONTEXTS": "ctx.json",
                   "ASOF_LIMIT": "10000", "ASOF_REQUIRE_CAPTURE_ID": "true",
                   "ASOF_REPORT": "out.xml", "ASOF_MARKDOWN_REPORT": "out.md"}
            proc = subprocess.run([sys.executable, "-I", str(ROOT/".github/asof_action.py")],
                                  cwd=d, env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("invalid input", proc.stderr)
            self.assertFalse((d/"out.xml").exists())
            self.assertFalse((d/"out.md").exists())

    def test_cli_and_action_reject_pair_binding_mismatch_without_writing_reports(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            for name,obj in (("corpus.json",RAW),("obs.json",self.obs),("ctx.json",self.ctx),
                             ("other.json",self.other_ctx),("other-obs.json",self.other)):
                (d/name).write_text(json.dumps(obj))
            base=[sys.executable,"-m","asof_guard","context-suite",str(d/"corpus.json"),str(d/"obs.json")]
            for name,code in (("ctx.json",0),("other.json",2)):
                result=subprocess.run(base+[str(d/name),"--require-capture-id","--format","markdown"],
                                      cwd=ROOT,capture_output=True,text=True)
                self.assertEqual(result.returncode,code,result.stderr)
                self.assertNotIn(A,result.stdout+result.stderr)
                if code==2:self.assertEqual(result.stdout,"")
                else:self.assertIn("Matching capture ID verified",result.stdout)
            scripts=[sys.executable,"-I",str(ROOT/".github/asof_action.py")]
            env={**os.environ,"GITHUB_WORKSPACE":tmp,"ASOF_CORPUS":"corpus.json","ASOF_OBSERVATIONS":"obs.json",
                 "ASOF_LIMIT":"10000","ASOF_REQUIRE_CAPTURE_ID":"true"}
            for i,(name,code) in enumerate((("ctx.json",0),("other.json",2),("",2))):
                report=f"out-{i}.xml"; md=f"out-{i}.md"
                proc=subprocess.run(scripts,cwd=d,env={**env,"ASOF_CONTEXTS":name,"ASOF_REPORT":report,
                                    "ASOF_MARKDOWN_REPORT":md},capture_output=True,text=True)
                self.assertEqual(proc.returncode,code,proc.stderr)
                if code==0:
                    self.assertEqual(ET.parse(d/report).find(".//property[@name='matched_capture_id']").get("value"),"true")
                    self.assertNotIn(A,(d/md).read_text())
                else:
                    self.assertFalse((d/report).exists())
                    self.assertFalse((d/md).exists())
            args=[sys.executable,"-m","asof_guard","compare-context",str(d/"corpus.json"),str(d/"obs.json"),
                  str(d/"ctx.json"),str(d/"other-obs.json"),str(d/"other.json"),"--require-capture-id"]
            proc=subprocess.run(args,cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["matched_capture_ids"],{"baseline":True,"candidate":True})
