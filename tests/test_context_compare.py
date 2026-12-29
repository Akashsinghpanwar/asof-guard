"""Verify independent membership regressions without hiding equal aggregate scores."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from asof_guard import (Corpus, ContractError, capture_context_suite, compare_context_suites,
                        context_comparison_junit_xml, context_comparison_markdown_summary, make_query_plan)
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


class ContextCompareTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT/"examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.rows)
        self.obs, self.good = self.capture(True)
        _, self.bad = self.capture(False)

    def capture(self, corrected, **kwargs):
        return capture_context_suite(self.corpus, lambda q: {
            "response": retrieve(self.rows,q,point_in_time=True),
            "context_source_ids": retrieve(self.rows,q,point_in_time=corrected)["source_ids"]}, **kwargs)

    def compare(self, previous, current, **kwargs):
        return compare_context_suites(self.corpus,self.obs,previous,self.obs,current,**kwargs)

    def test_fixed_answers_and_context_only_regressions(self):
        report=self.compare(self.good,self.bad)
        self.assertFalse(report["no_regressions"])
        self.assertEqual(report["candidate"]["summary"]["base_passed"],36)
        self.assertEqual(report["candidate"]["summary"]["passed"],20)
        self.assertEqual(report["transitions"]["context"],{"improved":0,"regressed":16,"unchanged":20})
        for name in ("value","evidence"):
            self.assertEqual(report["transitions"][name]["regressed"],0)
        self.assertEqual(ET.fromstring(context_comparison_junit_xml(report)).get("failures"),"16")
        self.assertIn("| Context membership | 0 | 16 | 20 |",context_comparison_markdown_summary(report))
        self.assertTrue(self.compare(self.bad,self.good)["no_regressions"])
        known=self.compare(self.bad,self.bad)
        self.assertTrue(known["no_regressions"])
        self.assertEqual(known["candidate"]["summary"]["passed"],20)
        self.assertIn("PASS (no new regressions)",context_comparison_markdown_summary(known))

    def test_equal_scores_swapped_missing_context_ids(self):
        old,new=deepcopy(self.good),deepcopy(self.good)
        a,b=[i for i,r in enumerate(old["contexts"]) if r["source_ids"]][:2]
        old["contexts"][a]["source_ids"]=[]
        new["contexts"][b]["source_ids"]=[]
        report=self.compare(old,new)
        self.assertEqual(report["baseline"]["summary"],report["candidate"]["summary"])
        self.assertFalse(report["no_regressions"])
        self.assertEqual(report["transitions"]["context"],{"improved":1,"regressed":1,"unchanged":34})
        self.assertEqual(ET.fromstring(context_comparison_junit_xml(report)).get("failures"),"1")

    def test_value_regression_even_when_combined_stays_failed(self):
        old,context=deepcopy(self.obs),deepcopy(self.good)
        idx=next(i for i,o in enumerate(old["observations"]) if o["response"]["status"]=="answer")
        case_id=old["observations"][idx]["case_id"]
        for r in context["contexts"]:
            if r["case_id"]==case_id:
                r["source_ids"]=[]
        new=deepcopy(old)
        new["observations"][idx]["response"]["value"]=987654
        report=compare_context_suites(self.corpus,old,context,new,context)
        self.assertEqual(report["transitions"]["full"]["regressed"],0)
        self.assertEqual(report["transitions"]["value"]["regressed"],1)
        self.assertFalse(report["no_regressions"])

    def test_all_four_captures_required_and_reports_redact(self):
        for i in range(4):
            args=[deepcopy(x) for x in (self.obs,self.good,self.obs,self.good)]
            args[i]["observations" if i%2==0 else "contexts"].pop()
            report=compare_context_suites(self.corpus,*args)
            self.assertFalse(report["comparable"])
            self.assertFalse(report["no_regressions"])
            self.assertIsNone(report["transitions"])
            self.assertIn("No paired transitions computed",context_comparison_markdown_summary(report))
            self.assertEqual(ET.fromstring(context_comparison_junit_xml(report)).get("failures"),"2")
        extra=deepcopy(self.good)
        extra["contexts"].append({"case_id":"PRIVATE-extra|identifier","source_ids":["PRIVATE-source"]})
        report=self.compare(self.good,extra)
        self.assertFalse(report["comparable"])
        self.assertNotIn("PRIVATE",context_comparison_junit_xml(report))
        self.assertNotIn("PRIVATE",context_comparison_markdown_summary(report))
        duplicate=deepcopy(self.good);duplicate["contexts"].append(duplicate["contexts"][0])
        with self.assertRaises(ContractError):
            self.compare(self.good,duplicate)
        with self.assertRaises(ContractError):
            self.compare(self.good,{**self.good,"corpus_sha256":"wrong"})

    def test_explicit_plan_and_order_independence(self):
        queries=[q["query"] for q in self.corpus.query_cases()[:4]]
        plan=make_query_plan(self.corpus,queries)
        obs,context=self.capture(True,query_plan=plan)
        report=compare_context_suites(self.corpus,obs,context,
                                      {**obs,"observations":list(reversed(obs["observations"]))},
                                      {**context,"contexts":list(reversed(context["contexts"]))},
                                      query_plan=plan)
        self.assertTrue(report["no_regressions"])
        self.assertIn("Query plan SHA-256:",context_comparison_markdown_summary(report))
        self.assertIn("| Candidate contexts | 4 | 4 | 4 | 0 | 0 | complete |",context_comparison_markdown_summary(report))

    def test_cli_formats_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths=[Path(tmp)/name for name in ("old","old-context","new","new-context")]
            for old,new,code in [(self.good,self.good,0),(self.good,self.bad,1),
                                 (self.good,{**self.good,"corpus_sha256":"wrong"},2)]:
                for p,obj in zip(paths,(self.obs,old,self.obs,new)):
                    p.write_text(json.dumps(obj))
                for fmt in ("json","junit","markdown"):
                    r=subprocess.run([sys.executable,"-m","asof_guard","compare-context",
                                      "examples/corpus.json",*map(str,paths),"--format",fmt],
                                     cwd=ROOT,capture_output=True,text=True)
                    self.assertEqual(r.returncode,code,r.stderr)
                    if code==2:
                        self.assertEqual(r.stdout,"")
                    elif fmt=="json":
                        self.assertEqual(json.loads(r.stdout)["no_regressions"],code==0)
                    elif fmt=="junit":
                        self.assertEqual(ET.fromstring(r.stdout).get("failures"),"0" if code==0 else "16")
                    else:
                        self.assertIn("**Result: "+("PASS (no new regressions)" if code==0 else "FAIL")+"**",r.stdout)
