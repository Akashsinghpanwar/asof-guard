import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from asof_guard import Corpus, make_query_plan, capture_suite
from examples.retrieval_demo import capture, retrieve

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "asof_action.py"


class ActionRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        raw = json.loads((ROOT / "examples/corpus.json").read_text())
        (self.cwd / "corpus.json").write_text(json.dumps(raw))
        self.data = capture(raw, point_in_time=True)
        self.raw = raw
        self.env = {**os.environ, "GITHUB_WORKSPACE": str(self.cwd),
                    "ASOF_CORPUS": "corpus.json", "ASOF_OBSERVATIONS": "observations.json",
                    "ASOF_REPORT": "report.xml", "ASOF_MARKDOWN_REPORT": "", "ASOF_LIMIT": "10000", "ASOF_QUERY_PLAN": ""}

    def run_action(self, data, **overrides):
        (self.cwd / "observations.json").write_text(json.dumps(data))
        return subprocess.run([sys.executable, "-I", str(SCRIPT)], cwd=self.cwd,
                              env={**self.env, **overrides}, capture_output=True, text=True)

    def test_success_and_caller_module_shadowing(self):
        (self.cwd/"asof_guard.py").write_text("raise RuntimeError('wrong module')")
        proc = self.run_action(self.data)
        self.assertEqual(proc.returncode,0,proc.stderr)
        xml=ET.parse(self.cwd/"report.xml").getroot()
        self.assertEqual(xml.get("tests"),"36")
        self.assertEqual(xml.get("failures"),"0")

    def test_missing_is_failure(self):
        data={**self.data,"observations":self.data["observations"][:-1]}
        proc=self.run_action(data)
        self.assertEqual(proc.returncode,1,proc.stderr)
        xml=ET.parse(self.cwd/"report.xml").getroot()
        self.assertEqual(xml.get("failures"),"1")
        self.assertEqual(xml.find(".//failure").get("message"),"MISSING_OBSERVATION")

    def test_invalid_data_no_report_or_leaked_value(self):
        data={**self.data,"corpus_sha256":"secret"}
        proc=self.run_action(data)
        self.assertEqual(proc.returncode,2)
        self.assertFalse((self.cwd/"report.xml").exists())
        self.assertNotIn("secret",proc.stderr)

    def test_excessive_json_nesting_no_reports_or_traceback(self):
        raw = '{"PRIVATE_TEST_KEY":' * 12000 + "0" + "}" * 12000
        (self.cwd / "observations.json").write_text(raw, encoding="utf-8")
        proc = subprocess.run([sys.executable, "-I", str(SCRIPT)], cwd=self.cwd,
                              env={**self.env, "ASOF_MARKDOWN_REPORT": "report.md"},
                              capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("PRIVATE_TEST_KEY", proc.stderr)
        self.assertFalse((self.cwd / "report.xml").exists())
        self.assertFalse((self.cwd / "report.md").exists())

    def test_report_refuses_overwrite(self):
        (self.cwd/"report.xml").write_text("keep")
        self.assertEqual(self.run_action(self.data).returncode,2)
        self.assertEqual((self.cwd/"report.xml").read_text(),"keep")

    def test_reject_outside_workspace(self):
        for options in [{"ASOF_REPORT":"../out.xml"}, {"ASOF_CORPUS":str(ROOT/"examples/corpus.json")}]:
            with self.subTest(options=options):
                self.assertEqual(self.run_action(self.data,**options).returncode,2)
                self.assertFalse((self.cwd/"report.xml").exists())

    def test_limit_and_literal_special_filename(self):
        self.assertEqual(self.run_action(self.data,ASOF_LIMIT="1").returncode,2)
        weird="report; echo not-a-command.xml"
        proc=self.run_action(self.data,ASOF_REPORT=weird)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertTrue((self.cwd/weird).is_file())

    def test_explicit_plan_and_missing_coverage(self):
        corpus = Corpus.from_json(self.raw)
        queries = json.loads((ROOT / "examples/custom_queries.json").read_text())
        plan = make_query_plan(corpus, queries)
        name = "plan; literal path.json"
        (self.cwd / name).write_text(json.dumps(plan))
        data = capture_suite(corpus, lambda q: retrieve(self.raw, q, point_in_time=True),
                             query_plan=plan)
        proc = self.run_action(data, ASOF_QUERY_PLAN=name)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("3/3 explicit plan cases covered", proc.stdout)
        xml = ET.parse(self.cwd / "report.xml").getroot()
        self.assertEqual(xml.get("tests"), "3")
        self.assertEqual(xml.get("failures"), "0")
        self.assertEqual(xml.find(".//property[@name='coverage.scope']").get("value"), "query_plan")
        self.assertEqual(len(xml.find(".//property[@name='coverage.plan_sha256']").get("value")), 64)
        partial = {**data, "observations": data["observations"][:-1]}
        proc = self.run_action(partial, ASOF_QUERY_PLAN=name, ASOF_REPORT="partial.xml")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        xml = ET.parse(self.cwd / "partial.xml").getroot()
        self.assertEqual(xml.get("tests"), "3")
        self.assertEqual(xml.get("failures"), "1")
        self.assertEqual(xml.find(".//failure").get("message"), "MISSING_OBSERVATION")

    def test_explicit_invalid_plan_does_not_fallback(self):
        (self.cwd / "null.json").write_text("null")
        (self.cwd / "wrong.json").write_text(json.dumps({"corpus_sha256":"secret","cases":[]}))
        for path in ["null.json", "wrong.json", "absent.json", str(ROOT/"examples/custom_queries.json")]:
            with self.subTest(path=path):
                proc = self.run_action(self.data, ASOF_QUERY_PLAN=path)
                self.assertEqual(proc.returncode, 2)
                self.assertFalse((self.cwd / "report.xml").exists())
                self.assertNotIn("secret", proc.stderr)

    def test_incremental_known_failures_and_reverse(self):
        from copy import deepcopy
        bad = capture(self.raw, point_in_time=False)
        baseline = self.cwd / "baseline.json"
        baseline.write_text(json.dumps(bad))
        for candidate, expected, name in [(bad,0,"known.xml"), (self.data,0,"improved.xml")]:
            proc=self.run_action(candidate,ASOF_BASELINE=baseline.name,ASOF_REPORT=name,ASOF_MARKDOWN_REPORT=name+".md")
            self.assertEqual(proc.returncode,expected,proc.stderr)
            self.assertIn("baseline 15/36 full passes",proc.stdout)
            root=ET.parse(self.cwd/name).getroot()
            self.assertEqual(root.get("failures"),"0")
            self.assertIn("**Result: PASS (no new regressions)**",(self.cwd/(name+".md")).read_text())
            self.assertEqual(root.find(".//property[@name='gate']").get("value"),"no_new_value_or_evidence_regressions")
        baseline.write_text(json.dumps(self.data))
        proc=self.run_action(bad,ASOF_BASELINE=baseline.name,ASOF_REPORT="reversed.xml")
        self.assertEqual(proc.returncode,1,proc.stderr)
        root=ET.parse(self.cwd/"reversed.xml").getroot()
        self.assertEqual(root.get("failures"),"21")
        self.assertIn("candidate 15/36 full passes",proc.stdout)
        # Same aggregates can conceal a regression at a different query.
        old,new=deepcopy(self.data),deepcopy(self.data)
        a,b=[i for i,row in enumerate(old["observations"]) if row["response"]["status"]=="answer"][:2]
        old["observations"][a]["response"]["source_ids"]=["private-source-a"]
        new["observations"][b]["response"]["source_ids"]=["private-source-b"]
        baseline.write_text(json.dumps(old))
        proc=self.run_action(new,ASOF_BASELINE=baseline.name,ASOF_REPORT="swapped.xml",ASOF_MARKDOWN_REPORT="swapped.md")
        self.assertEqual(proc.returncode,1,proc.stderr)
        root=ET.parse(self.cwd/"swapped.xml").getroot()
        self.assertEqual(root.get("failures"),"1")
        self.assertEqual(root.find(".//failure").get("message"),"EVIDENCE_REGRESSION")
        self.assertNotIn("private-source",(self.cwd/"swapped.xml").read_text())
        summary=(self.cwd/"swapped.md").read_text()
        self.assertIn("**Result: FAIL**",summary)
        self.assertIn("| Evidence | 1 | 1 | 34 |",summary)
        self.assertNotIn("private-source",summary)

    def test_incremental_requires_both_complete_and_valid_baseline(self):
        baseline=self.cwd/"baseline.json"
        baseline.write_text(json.dumps({**self.data,"observations":self.data["observations"][:-1]}))
        proc=self.run_action(self.data,ASOF_BASELINE=baseline.name)
        self.assertEqual(proc.returncode,1,proc.stderr)
        self.assertIn("Complete comparison: False",proc.stdout)
        root=ET.parse(self.cwd/"report.xml").getroot()
        self.assertEqual(root.get("failures"),"2")
        self.assertIn("MISSING_OBSERVATION",[e.get("message") for e in root.findall(".//failure")])
        baseline.write_text(json.dumps({**self.data,"corpus_sha256":"secret"}))
        for path in (baseline.name,"absent.json",str(ROOT/"examples/observations.json")):
            proc=self.run_action(self.data,ASOF_BASELINE=path,ASOF_REPORT="invalid.xml")
            self.assertEqual(proc.returncode,2)
            self.assertFalse((self.cwd/"invalid.xml").exists())
            self.assertNotIn("secret",proc.stderr)

    def test_context_gate_and_conflicting_baseline(self):
        corpus=Corpus.from_json(self.raw)
        def context(corrected):
            return {"corpus_sha256":corpus.sha256,"contexts":[
                {"case_id":q["case_id"],"source_ids":retrieve(self.raw,q["query"],point_in_time=corrected)["source_ids"]}
                for q in corpus.query_cases()]}
        path=self.cwd/"context.json"
        for corrected,code,failures in [(True,0,0),(False,1,16)]:
            path.write_text(json.dumps(context(corrected)))
            name=f"context-{corrected}.xml"
            proc=self.run_action(self.data,ASOF_CONTEXTS=path.name,ASOF_REPORT=name)
            self.assertEqual(proc.returncode,code,proc.stderr)
            self.assertIn("36/36 ordinary passes",proc.stdout)
            xml=ET.parse(self.cwd/name).getroot()
            self.assertEqual(xml.get("failures"),str(failures))
        extra=context(True)
        extra["contexts"].append({"case_id":"extra","source_ids":[]})
        path.write_text(json.dumps(extra))
        proc=self.run_action(self.data,ASOF_CONTEXTS=path.name,ASOF_REPORT="extra.xml")
        self.assertEqual(proc.returncode,1)
        self.assertIn("36/36 context + evidence passes",proc.stdout)
        self.assertIn("Complete observations and contexts: False",proc.stdout)
        self.assertEqual(ET.parse(self.cwd/"extra.xml").getroot().get("failures"),"1")
        proc=self.run_action(self.data,ASOF_CONTEXTS=path.name,ASOF_BASELINE="observations.json")
        self.assertEqual(proc.returncode,2)
        self.assertFalse((self.cwd/"report.xml").exists())
        for invalid in ("absent.json",str(ROOT/"examples/corpus.json")):
            proc=self.run_action(self.data,ASOF_CONTEXTS=invalid)
            self.assertEqual(proc.returncode,2)
            self.assertFalse((self.cwd/"report.xml").exists())
        path.write_text(json.dumps({"corpus_sha256":"private-secret","contexts":[]}))
        proc=self.run_action(self.data,ASOF_CONTEXTS=path.name)
        self.assertEqual(proc.returncode,2)
        self.assertNotIn("private-secret",proc.stderr)
        self.assertFalse((self.cwd/"report.xml").exists())


    def test_optional_markdown_report_matches_gate(self):
        corpus=Corpus.from_json(self.raw)
        good=self.run_action(self.data,ASOF_MARKDOWN_REPORT="ordinary.md",ASOF_REPORT="ordinary.xml")
        self.assertEqual(good.returncode,0,good.stderr)
        self.assertIn("**Result: PASS**",(self.cwd/"ordinary.md").read_text())
        self.assertEqual(ET.parse(self.cwd/"ordinary.xml").getroot().get("failures"),"0")
        for mode,corrected,code,failures in [("good",True,0,0),("bad",False,1,16),("extra",True,1,1)]:
            trace={"corpus_sha256":corpus.sha256,"contexts":[
                {"case_id":q["case_id"],"source_ids":retrieve(self.raw,q["query"],point_in_time=corrected)["source_ids"]}
                for q in corpus.query_cases()]}
            if mode=="extra":
                trace["contexts"].append({"case_id":"PRIVATE-extra|\nID","source_ids":["PRIVATE-source"]})
            (self.cwd/"contexts.json").write_text(json.dumps(trace))
            proc=self.run_action(self.data,ASOF_CONTEXTS="contexts.json",
                                 ASOF_REPORT=mode+".xml",ASOF_MARKDOWN_REPORT=mode+".md")
            self.assertEqual(proc.returncode,code,proc.stderr)
            report=ET.parse(self.cwd/(mode+".xml")).getroot()
            self.assertEqual(report.get("failures"),str(failures))
            summary=(self.cwd/(mode+".md")).read_text()
            self.assertIn("**Result: "+("PASS" if code==0 else "FAIL")+"**",summary)
            self.assertIn("| Ordinary value + evidence passes | 36 |",summary)
            self.assertIn("| Combined passes | "+("20" if mode=="bad" else "36")+" |",summary)
            self.assertNotIn("PRIVATE-",summary)
            if mode=="extra":
                self.assertIn("| Contexts | 36 | 37 | 36 | 0 | 1 | incomplete |",summary)

    def test_markdown_report_preflight_no_overwrite_or_fallback(self):
        (self.cwd/"keep.md").write_text("keep")
        (self.cwd/"alias").mkdir()
        for path in ("keep.md","report.xml","alias/../report.xml","../outside.md","missing/report.md"):
            with self.subTest(path=path):
                proc=self.run_action(self.data,ASOF_MARKDOWN_REPORT=path)
                self.assertEqual(proc.returncode,2,proc.stderr)
                self.assertFalse((self.cwd/"report.xml").exists())
        self.assertEqual((self.cwd/"keep.md").read_text(),"keep")
        with tempfile.TemporaryDirectory() as outside:
            (self.cwd/"link").symlink_to(outside,target_is_directory=True)
            proc=self.run_action(self.data,ASOF_MARKDOWN_REPORT="link/report.md")
            self.assertEqual(proc.returncode,2)
            self.assertFalse((Path(outside)/"report.md").exists())
            self.assertFalse((self.cwd/"report.xml").exists())
        proc=self.run_action(self.data,ASOF_BASELINE="missing-baseline.json",
                             ASOF_MARKDOWN_REPORT="invalid-baseline.md")
        self.assertEqual(proc.returncode,2)
        self.assertFalse((self.cwd/"invalid-baseline.md").exists())
        self.assertFalse((self.cwd/"report.xml").exists())
        proc=self.run_action({**self.data,"corpus_sha256":"PRIVATE"},
                             ASOF_MARKDOWN_REPORT="invalid.md")
        self.assertEqual(proc.returncode,2)
        self.assertFalse((self.cwd/"invalid.md").exists())
        self.assertFalse((self.cwd/"report.xml").exists())
        self.assertNotIn("PRIVATE",proc.stderr)

    def test_paired_context_gate_and_equal_aggregate_regression(self):
        from copy import deepcopy
        corpus = Corpus.from_json(self.raw)
        good = {"corpus_sha256": corpus.sha256, "contexts": [
            {"case_id": q["case_id"], "source_ids": retrieve(self.raw, q["query"], point_in_time=True)["source_ids"]}
            for q in corpus.query_cases()]}
        bad = {"corpus_sha256": corpus.sha256, "contexts": [
            {"case_id": q["case_id"], "source_ids": retrieve(self.raw, q["query"], point_in_time=False)["source_ids"]}
            for q in corpus.query_cases()]}
        (self.cwd/"baseline.json").write_text(json.dumps(self.data))
        configs = {"ASOF_BASELINE": "baseline.json", "ASOF_BASELINE_CONTEXTS": "old.json", "ASOF_CONTEXTS": "new.json"}
        swapped_old, swapped_new = deepcopy(good), deepcopy(good)
        a, b = [i for i, row in enumerate(good["contexts"]) if row["source_ids"]][:2]
        swapped_old["contexts"][a]["source_ids"] = []
        swapped_new["contexts"][b]["source_ids"] = []
        missing = deepcopy(good); missing["contexts"].pop()
        extra = deepcopy(good); extra["contexts"].append({"case_id": "PRIVATE-extra", "source_ids": ["PRIVATE-source"]})
        for name, old, new, code, failures in [
            ("known", bad, bad, 0, 0), ("improve", bad, good, 0, 0),
            ("regress", good, bad, 1, 16), ("swapped", swapped_old, swapped_new, 1, 1),
            ("missing", missing, good, 1, 2), ("extra", good, extra, 1, 2)]:
            with self.subTest(name=name):
                (self.cwd/"old.json").write_text(json.dumps(old))
                (self.cwd/"new.json").write_text(json.dumps(new))
                proc = self.run_action(self.data, **configs, ASOF_REPORT=name+".xml", ASOF_MARKDOWN_REPORT=name+".md")
                self.assertEqual(proc.returncode, code, proc.stderr)
                xml = ET.parse(self.cwd/(name+".xml")).getroot()
                md = (self.cwd/(name+".md")).read_text()
                self.assertEqual(xml.get("failures"), str(failures))
                self.assertIn("paired context gate", proc.stdout)
                self.assertIn("**Result: " + ("PASS (no new regressions)" if code == 0 else "FAIL")+"**", md)
                self.assertIn("| Ordinary passes | 36 | 36 |", md)
                self.assertNotIn("PRIVATE", md+(self.cwd/(name+".xml")).read_text()+proc.stdout)
                if name == "swapped":
                    self.assertIn("| Context membership | 1 | 1 | 34 |", md)
                if name in ("missing", "extra"):
                    self.assertIn("No paired transitions computed", md)

    def test_paired_context_partial_and_invalid_configurations_fail_closed(self):
        corpus = Corpus.from_json(self.raw)
        ctx = {"corpus_sha256": corpus.sha256, "contexts": [
            {"case_id": q["case_id"], "source_ids": retrieve(self.raw, q["query"], point_in_time=True)["source_ids"]}
            for q in corpus.query_cases()]}
        (self.cwd/"baseline.json").write_text(json.dumps(self.data))
        (self.cwd/"ctx.json").write_text(json.dumps(ctx))
        (self.cwd/"invalid.json").write_text(json.dumps({**ctx, "corpus_sha256":"PRIVATE"}))
        options = {"ASOF_BASELINE": "baseline.json", "ASOF_BASELINE_CONTEXTS": "ctx.json", "ASOF_CONTEXTS": "ctx.json"}
        for override in [
            {"ASOF_BASELINE":""}, {"ASOF_BASELINE_CONTEXTS":""}, {"ASOF_CONTEXTS":""},
            {"ASOF_BASELINE":"", "ASOF_CONTEXTS":""}, {"ASOF_BASELINE_CONTEXTS":"absent.json"},
            {"ASOF_BASELINE_CONTEXTS":str(ROOT/"examples/corpus.json")}, {"ASOF_BASELINE_CONTEXTS":"invalid.json"}]:
            with self.subTest(override=override):
                proc = self.run_action(self.data, **{**options, **override}, ASOF_MARKDOWN_REPORT="report.md")
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertFalse((self.cwd/"report.xml").exists())
                self.assertFalse((self.cwd/"report.md").exists())
                self.assertNotIn("PRIVATE",proc.stderr)

    def test_strict_context_action_refuses_silent_downgrade(self):
        from copy import deepcopy
        corpus = Corpus.from_json(self.raw)
        good = {"corpus_sha256":corpus.sha256,"contexts":[
            {"case_id":q["case_id"],"source_ids":retrieve(self.raw,q["query"],point_in_time=True)["source_ids"]}
            for q in corpus.query_cases()]}
        bad = deepcopy(good)
        bad["contexts"][0]["source_ids"].append("PRIVATE-unknown")
        for name,obj in (("good.json",good),("bad.json",bad),("baseline.json",self.data)):
            (self.cwd/name).write_text(json.dumps(obj))
        configs = [
            ("absolute",1,{"ASOF_CONTEXTS":"bad.json","ASOF_REQUIRE_KNOWN_CONTEXT":"true"}),
            ("paired",1,{"ASOF_CONTEXTS":"bad.json","ASOF_BASELINE_CONTEXTS":"good.json","ASOF_BASELINE":"baseline.json","ASOF_REQUIRE_KNOWN_CONTEXT":"true"}),
            ("known",0,{"ASOF_CONTEXTS":"bad.json","ASOF_BASELINE_CONTEXTS":"bad.json","ASOF_BASELINE":"baseline.json","ASOF_REQUIRE_KNOWN_CONTEXT":"true"}),
            ("ordinary",0,{"ASOF_CONTEXTS":"bad.json","ASOF_REQUIRE_KNOWN_CONTEXT":"false"}),
            ("missing-context",2,{"ASOF_REQUIRE_KNOWN_CONTEXT":"true"}),
            ("missing-baseline-context",2,{"ASOF_CONTEXTS":"bad.json","ASOF_BASELINE":"baseline.json","ASOF_REQUIRE_KNOWN_CONTEXT":"true"}),
            ("bad-setting",2,{"ASOF_CONTEXTS":"bad.json","ASOF_REQUIRE_KNOWN_CONTEXT":"TRUE"}),
        ]
        for name,code,opts in configs:
            with self.subTest(name=name):
                p = self.run_action(self.data,ASOF_REPORT=name+".xml",ASOF_MARKDOWN_REPORT=name+".md",**opts)
                self.assertEqual(p.returncode,code,p.stderr)
                if code==2:
                    self.assertFalse((self.cwd/(name+".xml")).exists())
                    self.assertFalse((self.cwd/(name+".md")).exists())
                else:
                    xml = (self.cwd/(name+".xml")).read_text()
                    md = (self.cwd/(name+".md")).read_text()
                    self.assertEqual(ET.fromstring(xml).get("failures"),str(code))
                    self.assertNotIn("PRIVATE",xml+md)
                    if name!="ordinary":
                        self.assertIn("Strict knowledge gate enabled",md)
