import json
from pathlib import Path
import subprocess
import sys
import unittest

from asof_guard.demo import demo_report, load_demo_corpus
from examples.retrieval_demo import capture

ROOT = Path(__file__).resolve().parents[1]


class InstalledDemoTests(unittest.TestCase):
    def test_bundled_fixture_matches_existing_example(self):
        rows = json.loads((ROOT/"examples/corpus.json").read_text())
        self.assertEqual(load_demo_corpus(),rows)
        self.assertEqual(capture(rows,point_in_time=True),capture(load_demo_corpus(),point_in_time=True))

    def test_report_is_computed_and_demonstrates_failure(self):
        result=demo_report()
        self.assertEqual(result["fixture"],"synthetic_refund_policy")
        sample=result["sample"]
        self.assertEqual(sample["effective_only"]["response"]["value"],sample["as_of"]["response"]["value"])
        self.assertTrue(sample["effective_only"]["value_ok"])
        self.assertFalse(sample["effective_only"]["evidence_ok"])
        self.assertIn("FUTURE_KNOWLEDGE",sample["effective_only"]["issues"])
        self.assertTrue(sample["as_of"]["passed"])
        for name,n in [("effective_only",15),("as_of",36)]:
            report=result["boundary_replay"][name]
            self.assertEqual(report["passed"],n)
            self.assertTrue(report["coverage_complete"])

    def test_cli_text_and_machine_readable(self):
        command=[sys.executable,"-m","asof_guard","demo"]
        result=subprocess.run(command,cwd=ROOT,capture_output=True,check=True)
        self.assertIn(b"Value: PASS | Evidence: FAIL",result.stdout)
        self.assertIn(b"15/36 -> 36/36",result.stdout)
        self.assertEqual(result.stderr,b"")
        machine=subprocess.run(command+["--format","json"],cwd=ROOT,capture_output=True,check=True)
        self.assertEqual(json.loads(machine.stdout),demo_report())

    def test_context_demo_keeps_answers_identical_and_checks_membership(self):
        from asof_guard.demo import context_demo_report
        result = context_demo_report()
        self.assertTrue(result["demonstrated"])
        self.assertTrue(result["identical_scripted_responses"])
        for name, expected in [("eligible", 36), ("latest", 20), ("removed_ids", 11)]:
            replay = result["context_replay"][name]
            self.assertTrue(replay["coverage_complete"])
            self.assertEqual(replay["base_passed"], 36)
            self.assertEqual(replay["passed"], expected)
        sample = result["sample"]
        self.assertTrue(sample["response"]["source_ids"])
        self.assertTrue(set(sample["response"]["source_ids"]).isdisjoint(sample["context_source_ids"]))
        self.assertIn("CITATION_NOT_IN_CONTEXT", sample["issues"])

    def test_context_demo_cli_text_and_json_outside_checkout(self):
        from asof_guard.demo import context_demo_report
        import tempfile
        import os
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PYTHONPATH=str(ROOT))
            command = [sys.executable, "-m", "asof_guard", "demo", "--context"]
            result = subprocess.run(command, cwd=tmp, env=env, capture_output=True, check=True)
            self.assertIn(b"Latest context: ordinary 36/36, with context 20/36", result.stdout)
            self.assertIn(b"CITATION_NOT_IN_CONTEXT", result.stdout)
            self.assertEqual(result.stderr, b"")
            machine = subprocess.run(command + ["--format", "json"], cwd=tmp, env=env,
                                     capture_output=True, check=True)
            self.assertEqual(json.loads(machine.stdout), context_demo_report())

    def test_knowledge_demo_computes_strict_failure_without_changing_citations(self):
        from asof_guard.demo import knowledge_demo_report
        from examples.context_knowledge_demo import replay
        report = knowledge_demo_report()
        self.assertTrue(report["demonstrated"])
        self.assertTrue(report["identical_scripted_responses"])
        clean, future = (report["knowledge_replay"][k] for k in ("eligible","future"))
        self.assertEqual((clean["membership_passed"],clean["strict_passed"]),(36,36))
        self.assertEqual((future["membership_passed"],future["strict_passed"],future["future_context_cases"]),(36,6,30))
        self.assertTrue(future["coverage_complete"])
        self.assertTrue(future["membership_all_passed"])
        self.assertFalse(future["strict_all_passed"])
        fixture = replay(load_demo_corpus())
        self.assertEqual(fixture["strict"]["passed"],future["strict_passed"])
        sample = report["sample"]
        self.assertTrue(sample["response"]["source_ids"])
        self.assertTrue(set(sample["response"]["source_ids"]).issubset(sample["context_source_ids"]))
        self.assertTrue(set(sample["future_context_source_ids"]).issubset(sample["context_source_ids"]))
        self.assertFalse(set(sample["response"]["source_ids"]) & set(sample["future_context_source_ids"]))
        self.assertEqual(sample["issues"],["FUTURE_CONTEXT_KNOWLEDGE"])

    def test_knowledge_demo_cli_outside_checkout(self):
        from asof_guard.demo import knowledge_demo_report
        import tempfile
        import os
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PYTHONPATH=str(ROOT))
            command = [sys.executable,"-m","asof_guard","demo","--knowledge"]
            result = subprocess.run(command,cwd=tmp,env=env,capture_output=True,check=True)
            self.assertIn(b"Eligible + future evidence: membership 36/36, strict knowledge 6/36",result.stdout)
            self.assertIn(b"FUTURE_CONTEXT_KNOWLEDGE",result.stdout)
            self.assertEqual(result.stderr,b"")
            machine = subprocess.run(command+["--format","json"],cwd=tmp,env=env,capture_output=True,check=True)
            self.assertEqual(json.loads(machine.stdout),knowledge_demo_report())
            conflicting = subprocess.run(command+["--context"],cwd=tmp,env=env,capture_output=True)
            self.assertEqual(conflicting.returncode,2)
            self.assertEqual(conflicting.stdout,b"")
