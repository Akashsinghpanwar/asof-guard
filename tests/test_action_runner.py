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
                    "ASOF_REPORT": "report.xml", "ASOF_LIMIT": "10000", "ASOF_QUERY_PLAN": ""}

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
