"""Membership is independent of eligibility and numeric correctness."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, ContractError, grade_context_suite, grade_suite, make_query_plan, capture_suite
from examples.retrieval_demo import capture, retrieve

ROOT=Path(__file__).resolve().parents[1]
RAW=json.loads((ROOT/"examples/corpus.json").read_text())


class ContextSuiteTests(unittest.TestCase):
    def setUp(self):
        self.corpus=Corpus.from_json(RAW)
        self.observations=capture(RAW,point_in_time=True)
        # In this controlled fixture the independent scripted retriever emits
        # IDs, which we record as the actual context. No LLM is involved.
        self.contexts=self.build_contexts(True)

    def build_contexts(self, corrected):
        return {"corpus_sha256":self.corpus.sha256, "contexts":[
            {"case_id":case["case_id"],
             "source_ids":retrieve(RAW,case["query"],point_in_time=corrected)["source_ids"]}
            for case in reversed(self.corpus.query_cases())]}

    def test_complete_and_wrong_context(self):
        good=grade_context_suite(self.corpus,self.observations,self.contexts)
        self.assertTrue(good["all_passed"])
        self.assertEqual(good["summary"]["passed"],36)
        wrong=grade_context_suite(self.corpus,self.observations,self.build_contexts(False))
        self.assertFalse(wrong["all_passed"])
        self.assertEqual(wrong["summary"]["base_passed"],36)
        self.assertLess(wrong["summary"]["passed"],36)
        failures=[r for r in wrong["results"] if not r["passed"]]
        self.assertTrue(all(r["base_passed"] and r["issues"]==["CITATION_NOT_IN_CONTEXT"] for r in failures))

    def test_membership_does_not_replace_eligibility(self):
        wrong_obs=capture(RAW,point_in_time=False)
        report=grade_context_suite(self.corpus,wrong_obs,self.build_contexts(False))
        self.assertEqual(report["summary"]["citations_in_context"],36)
        self.assertEqual(report["summary"]["passed"],15)
        self.assertFalse(report["all_passed"])

    def test_missing_empty_and_unexpected_context(self):
        contexts=deepcopy(self.contexts)
        contexts["contexts"].pop()
        report=grade_context_suite(self.corpus,self.observations,contexts)
        self.assertFalse(report["all_passed"])
        self.assertFalse(report["context_coverage"]["complete"])
        self.assertEqual(sum("MISSING_CONTEXT" in r["issues"] for r in report["results"]),1)
        empty={**self.contexts,"contexts":[]}
        self.assertFalse(grade_context_suite(self.corpus,self.observations,empty)["all_passed"])
        extra=deepcopy(self.contexts)
        extra["contexts"].append({"case_id":"extra","source_ids":[]})
        report=grade_context_suite(self.corpus,self.observations,extra)
        self.assertEqual(report["summary"]["passed"],36)
        self.assertFalse(report["all_passed"])
        self.assertEqual(report["context_coverage"]["unexpected_case_ids"],["extra"])
        incomplete={**self.observations,"observations":self.observations["observations"][:-1]}
        self.assertFalse(grade_context_suite(self.corpus,incomplete,self.contexts)["all_passed"])

    def test_reject_malformed_and_duplicate_trace(self):
        bad=[]
        for item in [{"case_id":"a","source_ids":["x","x"]},
                     {"case_id":"a","source_ids":"x"},
                     {"case_id":"a","source_ids":[1]},
                     {"case_id":"a","source_ids":[],"query":{}}]:
            bad.append({**self.contexts,"contexts":[item]})
        bad.extend([{**self.contexts,"corpus_sha256":"old"},
                    {**self.contexts,"contexts":self.contexts["contexts"]+[self.contexts["contexts"][0]]}])
        for data in bad:
            with self.subTest(data=data), self.assertRaises(ContractError):
                grade_context_suite(self.corpus,self.observations,data)

    def test_custom_scope_and_cli(self):
        subset=self.corpus.query_cases()[::11]
        ids={c["case_id"] for c in subset}
        plan=make_query_plan(self.corpus,[r["query"] for r in subset])
        obs=capture_suite(self.corpus,lambda q:retrieve(RAW,q,point_in_time=True),query_plan=plan)
        context={**self.contexts,"contexts":[r for r in self.contexts["contexts"] if r["case_id"] in ids]}
        self.assertTrue(grade_context_suite(self.corpus,obs,context,query_plan=plan)["all_passed"])
        with tempfile.TemporaryDirectory() as tmp:
            paths=[Path(tmp)/name for name in ("obs.json","context.json","plan.json")]
            for path,data in zip(paths,(obs,context,plan)):
                path.write_text(json.dumps(data))
            args=[sys.executable,"-m","asof_guard","context-suite","examples/corpus.json",
                  str(paths[0]),str(paths[1]),"--plan",str(paths[2])]
            result=subprocess.run(args,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertTrue(json.loads(result.stdout)["all_passed"])
            paths[1].write_text(json.dumps({**context,"contexts":[]}))
            result=subprocess.run(args,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,1,result.stderr)
            paths[1].write_text(json.dumps({**context,"corpus_sha256":"stale"}))
            result=subprocess.run(args,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertEqual(result.stdout,b"")

    def test_counterfactual_archive_replay(self):
        from examples.context_replay import replay
        for relative,total,actual in [("examples/corpus.json",36,20),
                                      ("examples/pep719/corpus.json",132,84)]:
            rows=json.loads((ROOT/relative).read_text())
            result=replay(rows)
            self.assertTrue(result["eligible_context"]["all_passed"])
            self.assertEqual(result["eligible_context"]["passed"],total)
            self.assertEqual(result["latest_context"]["base_passed"],total)
            self.assertEqual(result["latest_context"]["passed"],actual)
            self.assertFalse(result["latest_context"]["all_passed"])

    def test_junit_gate_and_both_coverages(self):
        from xml.etree import ElementTree as ET
        from asof_guard import context_junit_xml
        good=grade_context_suite(self.corpus,self.observations,self.contexts)
        root=ET.fromstring(context_junit_xml(good))
        self.assertEqual(root.get("tests"),"36")
        self.assertEqual(root.get("failures"),"0")
        self.assertEqual(root.find(".//property[@name='summary.base_passed']").get("value"),"36")
        bad=grade_context_suite(self.corpus,self.observations,self.build_contexts(False))
        root=ET.fromstring(context_junit_xml(bad))
        self.assertEqual(root.get("failures"),"16")
        self.assertTrue(all(f.get("message")=="CITATION_NOT_IN_CONTEXT" for f in root.findall(".//failure")))
        # All remaining answers can pass while the independent trace coverage
        # is incomplete. Extra arbitrary IDs cannot corrupt or leak into XML.
        data=deepcopy(self.contexts)
        row=data["contexts"].pop()
        data["contexts"].append({"case_id":"private-extra\x01id","source_ids":["private-source"]})
        obs={**self.observations,"observations":[r for r in self.observations["observations"]
                                                if r["case_id"]!=row["case_id"]]}
        report=grade_context_suite(self.corpus,obs,data)
        self.assertEqual(report["summary"]["passed"],35)
        xml=context_junit_xml(report)
        root=ET.fromstring(xml)
        self.assertEqual(root.get("failures"),"3")
        self.assertEqual({f.get("message") for f in root.findall(".//failure")},
                         {"MISSING_OBSERVATION","MISSING_CONTEXT","UNEXPECTED_CONTEXT"})
        self.assertNotIn("private-",xml)
        empty=grade_context_suite(self.corpus,{**self.observations,"observations":[]},
                                  {**self.contexts,"contexts":[]})
        self.assertEqual(ET.fromstring(context_junit_xml(empty)).get("failures"),"72")

    def test_junit_cli_exit_status(self):
        from xml.etree import ElementTree as ET
        with tempfile.TemporaryDirectory() as tmp:
            obs,ctx=Path(tmp)/"obs.json",Path(tmp)/"contexts.json"
            obs.write_text(json.dumps(self.observations))
            args=[sys.executable,"-m","asof_guard","context-suite","examples/corpus.json",
                  str(obs),str(ctx),"--format","junit"]
            for data,code,failures in [(self.contexts,0,0),(self.build_contexts(False),1,16)]:
                ctx.write_text(json.dumps(data))
                proc=subprocess.run(args,cwd=ROOT,capture_output=True)
                self.assertEqual(proc.returncode,code,proc.stderr)
                self.assertEqual(ET.fromstring(proc.stdout).get("failures"),str(failures))
            ctx.write_text("{}")
            proc=subprocess.run(args,cwd=ROOT,capture_output=True)
            self.assertEqual(proc.returncode,2)
            self.assertEqual(proc.stdout,b"")

    def test_markdown_distinguishes_context_failure_and_coverage(self):
        from asof_guard import context_markdown_summary
        good=grade_context_suite(self.corpus,self.observations,self.contexts)
        text=context_markdown_summary(good)
        self.assertIn("**Result: PASS**",text)
        self.assertIn("| Combined passes | 36 |",text)
        bad=grade_context_suite(self.corpus,self.observations,self.build_contexts(False))
        text=context_markdown_summary(bad)
        self.assertIn("**Result: FAIL**",text)
        self.assertIn("| Ordinary value + evidence passes | 36 |",text)
        self.assertIn("| Combined passes | 20 |",text)
        self.assertIn("| Ordinary pass, combined failure | 16 |",text)
        self.assertIn("| `CITATION_NOT_IN_CONTEXT` | 16 |",text)
        # Extra context is a coverage failure even when every observed row passes.
        extra=deepcopy(self.contexts)
        extra["contexts"].append({"case_id":"private-extra|\n\x01", "source_ids":["private-source"]})
        report=grade_context_suite(self.corpus,self.observations,extra)
        text=context_markdown_summary(report)
        self.assertIn("**Result: FAIL**",text)
        self.assertIn("| Combined passes | 36 |",text)
        self.assertIn("| Contexts | 36 | 37 | 36 | 0 | 1 | incomplete |",text)
        self.assertIn("| Observations | 36 | 36 | 36 | 0 | 0 | complete |",text)
        for private in ("private-extra","private-source","refund_days","refund-v1","2026-02-10"):
            self.assertNotIn(private,text)
        empty=grade_context_suite(self.corpus,{**self.observations,"observations":[]},
                                  {**self.contexts,"contexts":[]})
        text=context_markdown_summary(empty)
        self.assertIn("**Result: FAIL**",text)
        self.assertIn("| Contexts | 36 | 0 | 0 | 36 | 0 | incomplete |",text)
        self.assertIn("| Observations | 36 | 0 | 0 | 36 | 0 | incomplete |",text)

    def test_markdown_custom_scope_cli(self):
        from asof_guard import context_markdown_summary
        plan=make_query_plan(self.corpus,[self.corpus.query_cases()[0]["query"]])
        ids={c["case_id"] for c in plan["cases"]}
        obs=capture_suite(self.corpus,lambda q:retrieve(RAW,q,point_in_time=True),query_plan=plan)
        ctx={**self.contexts,"contexts":[r for r in self.contexts["contexts"] if r["case_id"] in ids]}
        with tempfile.TemporaryDirectory() as tmp:
            paths=[Path(tmp)/name for name in ("obs.json","context.json","plan.json")]
            for path,data in zip(paths,(obs,ctx,plan)):
                path.write_text(json.dumps(data))
            args=[sys.executable,"-m","asof_guard","context-suite","examples/corpus.json",
                  str(paths[0]),str(paths[1]),"--plan",str(paths[2]),"--format","markdown"]
            for data,code in [(ctx,0),({**ctx,"contexts":[]},1)]:
                paths[1].write_text(json.dumps(data))
                proc=subprocess.run(args,cwd=ROOT,capture_output=True,text=True)
                self.assertEqual(proc.returncode,code,proc.stderr)
                expected=context_markdown_summary(grade_context_suite(self.corpus,obs,data,query_plan=plan))
                self.assertEqual(proc.stdout,expected)
                self.assertIn("## Explicit query-plan coverage",proc.stdout)
                self.assertIn("Query plan SHA-256",proc.stdout)
            paths[1].write_text("{}")
            proc=subprocess.run(args,cwd=ROOT,capture_output=True)
            self.assertEqual(proc.returncode,2)
            self.assertEqual(proc.stdout,b"")
