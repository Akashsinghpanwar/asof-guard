from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from asof_guard import (Corpus, ContractError, capture_context_suite, make_query_plan,
                        grade_context_suite, compare_context_suites, grade_repeated_context_suites,
                        context_junit_xml, context_markdown_summary, context_comparison_junit_xml,
                        context_comparison_markdown_summary, repeated_context_markdown_summary)
from examples.agent_memory.known_history import build, BACKGROUND, archive_replay
from examples.agent_memory.replay import ORACLE

ROOT=Path(__file__).resolve().parents[1]


class ContextEligibilityTests(unittest.TestCase):
    def setUp(self):
        self.corpus,self.plan,self.clean,self.stale=build()

    def grade(self,pair,**kw):
        return grade_context_suite(self.corpus,*pair,query_plan=self.plan,
                                   require_capture_id=True,**kw)

    def test_same_answer_and_exact_evidence_but_known_stale_context(self):
        known=self.grade(self.stale,require_known_context=True)
        strong=self.grade(self.stale,require_eligible_fact_context=True)
        self.assertTrue(known["all_passed"])
        self.assertTrue(strong["require_known_context"])
        self.assertEqual(strong["summary"]["base_passed"],8)
        self.assertEqual(strong["summary"]["known_context_passed"],8)
        self.assertEqual(strong["summary"]["eligible_fact_context_passed"],1)
        self.assertEqual(strong["summary"]["passed"],1)
        self.assertEqual(sum("INELIGIBLE_FACT_CONTEXT" in row["issues"] for row in strong["results"]),7)
        self.assertTrue(all(row["context_knowledge_ok"] and row["citations_in_context"] for row in strong["results"]))
        self.assertTrue(self.grade(self.clean,require_eligible_fact_context=True)["all_passed"])
        self.assertNotIn("require_eligible_fact_context",known)
        self.assertNotIn("eligible_fact_context_passed",known["summary"])
        self.assertNotIn("policy-old",context_markdown_summary(strong))
        self.assertNotIn("policy-old",context_junit_xml(strong))
        self.assertEqual(ET.fromstring(context_junit_xml(strong)).get("failures"),"7")

    def test_frozen_archives_already_known_versions(self):
        reports = archive_replay()
        for label, total, eligible in (("refund",36,16),("pep719",132,24)):
            with self.subTest(fixture=label):
                self.assertEqual(reports[label]["known"]["passed"],total)
                self.assertEqual(reports[label]["eligible"]["base_passed"],total)
                self.assertEqual(reports[label]["eligible"]["known_context_passed"],total)
                self.assertEqual(reports[label]["eligible"]["passed"],eligible)

    def test_global_known_gate_remains_active_and_other_fact_context_allowed(self):
        extra=deepcopy(self.clean)
        extra[1]["contexts"][0]["source_ids"].append("unregistered-private")
        report=self.grade(extra,require_eligible_fact_context=True)
        self.assertFalse(report["all_passed"])
        self.assertTrue(report["results"][0]["context_fact_eligibility_ok"])
        self.assertFalse(report["results"][0]["context_knowledge_ok"])
        self.assertIn("UNKNOWN_CONTEXT_SOURCE",report["results"][0]["issues"])
        self.assertNotIn("unregistered-private",context_markdown_summary(report))
        # Other-fact background can be outside its own effective interval;
        # a later unavailable other-fact source is still globally disallowed.
        future=dict(source_id="other-future",fact="workspace_theme",value="Light",
                    effective_from="2027-01-01",known_from="2026-04-01")
        corpus=Corpus.from_json(ORACLE+[BACKGROUND,future])
        plan=make_query_plan(corpus,[dict(fact="workspace_plan",effective_on="2026-02-20",known_on="2026-02-20")])
        def callback(q):
            return dict(response=dict(status="answer",value="Pro",source_ids=["policy-new"]),
                        context_source_ids=["policy-new","other-background","other-future"])
        pair=capture_context_suite(corpus,callback,query_plan=plan)
        row=grade_context_suite(corpus,*pair,query_plan=plan,require_eligible_fact_context=True)["results"][0]
        self.assertTrue(row["context_fact_eligibility_ok"])
        self.assertEqual(row["future_context_source_ids"],["other-future"])
        self.assertFalse(row["passed"])

    def test_not_yet_effective_and_ambiguous_eligible_context(self):
        a=dict(source_id="active",fact="plan",value="Basic",effective_from="2026-01-01",known_from="2026-01-01")
        b=dict(source_id="announced",fact="plan",value="Pro",effective_from="2026-04-01",known_from="2026-01-01")
        corpus=Corpus.from_json([a,b])
        q=dict(fact="plan",effective_on="2026-02-01",known_on="2026-02-01")
        plan=make_query_plan(corpus,[q])
        pair=capture_context_suite(corpus,lambda q: dict(response=dict(status="answer",value="Basic",source_ids=["active"]),
            context_source_ids=["active","announced"]),query_plan=plan)
        row=grade_context_suite(corpus,*pair,query_plan=plan,require_eligible_fact_context=True)["results"][0]
        self.assertTrue(row["context_knowledge_ok"])
        self.assertEqual(row["ineligible_fact_context_source_ids"],["announced"])
        self.assertFalse(row["passed"])
        ambiguous=Corpus.from_json([a,{**b,"effective_from":"2026-01-01"}])
        plan=make_query_plan(ambiguous,[q])
        pair=capture_context_suite(ambiguous,lambda q: dict(response=dict(status="abstain",source_ids=[]),
            context_source_ids=["active","announced"]),query_plan=plan)
        self.assertTrue(grade_context_suite(ambiguous,*pair,query_plan=plan,require_eligible_fact_context=True)["all_passed"])

    def test_missing_context_and_invalid_flags(self):
        missing=deepcopy(self.clean)
        missing[1]["contexts"].pop()
        result=self.grade(missing,require_eligible_fact_context=True)
        self.assertFalse(result["all_passed"])
        self.assertEqual(result["summary"]["eligible_fact_context_passed"],7)
        for fn in (lambda: self.grade(self.clean,require_eligible_fact_context="true"),
                   lambda: self.grade(self.clean,require_known_context="false",require_eligible_fact_context=True),
                   lambda: grade_repeated_context_suites(self.corpus,[],expected_trials=2,query_plan=self.plan,require_eligible_fact_context=1)):
            with self.assertRaises(ContractError):
                fn()

    def test_paired_regression_and_repeated_independent_trials(self):
        report=compare_context_suites(self.corpus,*self.clean,*self.stale,query_plan=self.plan,require_eligible_fact_context=True)
        self.assertFalse(report["no_regressions"])
        self.assertEqual(report["transitions"]["knowledge"]["regressed"],0)
        self.assertEqual(report["transitions"]["fact_eligibility"]["regressed"],7)
        self.assertEqual(ET.fromstring(context_comparison_junit_xml(report)).get("failures"),"7")
        self.assertIn("| Same-fact context eligibility | 0 | 7 | 1 |",context_comparison_markdown_summary(report))
        reverse=compare_context_suites(self.corpus,*self.stale,*self.clean,query_plan=self.plan,require_eligible_fact_context=True)
        self.assertTrue(reverse["no_regressions"])
        repeated=grade_repeated_context_suites(self.corpus,[self.clean,self.stale],expected_trials=2,
                    query_plan=self.plan,require_eligible_fact_context=True)
        self.assertEqual(repeated["summary"]["eligible_fact_context_passed"],9)
        self.assertEqual(repeated["summary"]["known_context_passed"],16)
        self.assertEqual(repeated["stability"]["intermittent_fact_eligibility"],7)
        text=repeated_context_markdown_summary(repeated)
        self.assertIn("| Intermittent same-fact eligibility | 7 |",text)
        self.assertNotIn("policy-old",text)

    def test_cli_and_composite_runner_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            files={"corpus.json":ORACLE+[BACKGROUND],"plan.json":self.plan,
                   "clean.json":self.clean[0],"clean-context.json":self.clean[1],
                   "stale.json": self.stale[0],"stale-context.json":self.stale[1]}
            for name,value in files.items():
                (p/name).write_text(json.dumps(value))
            args=[sys.executable,"-m","asof_guard"]
            path=lambda n: str(p/n)
            commands=[
                ["context-suite",path("corpus.json"),path("stale.json"),path("stale-context.json"),"--format","junit"],
                ["compare-context",path("corpus.json"),path("clean.json"),path("clean-context.json"),path("stale.json"),path("stale-context.json"),"--format","markdown"],
                ["repeat-context",path("corpus.json"),path("clean.json"),path("clean-context.json"),path("stale.json"),path("stale-context.json"),"--trials","2","--format","markdown"],
            ]
            for command in commands:
                with self.subTest(command=command[0]):
                    clean=subprocess.run(args+command+["--plan",path("plan.json"),"--require-known-context"],cwd=ROOT,capture_output=True,text=True)
                    self.assertEqual(clean.returncode,0,clean.stderr)
                    bad=subprocess.run(args+command+["--plan",path("plan.json"),"--require-eligible-fact-context"],cwd=ROOT,capture_output=True,text=True)
                    self.assertEqual(bad.returncode,1,bad.stderr)
                    self.assertNotIn("policy-old",bad.stdout)
            env={**os.environ,"GITHUB_WORKSPACE":tmp,"ASOF_CORPUS":"corpus.json","ASOF_OBSERVATIONS":"stale.json",
                 "ASOF_CONTEXTS":"stale-context.json","ASOF_LIMIT":"10000","ASOF_QUERY_PLAN":"plan.json",
                 "ASOF_REPORT":"result.xml","ASOF_REQUIRE_ELIGIBLE_FACT_CONTEXT":"true"}
            proc=subprocess.run([sys.executable,"-I",str(ROOT/".github/asof_action.py")],cwd=tmp,env=env,capture_output=True,text=True)
            self.assertEqual(proc.returncode,1,proc.stderr)
            self.assertEqual(ET.parse(p/"result.xml").getroot().get("failures"),"7")
            paired=subprocess.run([sys.executable,"-I",str(ROOT/".github/asof_action.py")],cwd=tmp,
                env={**env,"ASOF_REPORT":"paired.xml","ASOF_BASELINE":"clean.json","ASOF_BASELINE_CONTEXTS":"clean-context.json"},
                capture_output=True,text=True)
            self.assertEqual(paired.returncode,1,paired.stderr)
            self.assertEqual(ET.parse(p/"paired.xml").getroot().get("failures"),"7")
            invalid=subprocess.run([sys.executable,"-I",str(ROOT/".github/asof_action.py")],cwd=tmp,env={**env,"ASOF_REPORT":"invalid.xml","ASOF_CONTEXTS":""},capture_output=True,text=True)
            self.assertEqual(invalid.returncode,2)
            self.assertFalse((p/"invalid.xml").exists())
