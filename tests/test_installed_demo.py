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
