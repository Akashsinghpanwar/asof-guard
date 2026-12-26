import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from asof_guard import Corpus, Query, grade_suite, junit_xml

ROOT = Path(__file__).resolve().parents[1]


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.c = Corpus.from_json(json.loads((ROOT / "examples/corpus.json").read_text()))
        self.rows = []
        for case in self.c.cases():
            r = case["expected"]
            self.rows.append({"query": case["query"], "case_id": case["case_id"],
                              "response": {"status": r["status"], "value": r["value"],
                                           "source_ids": list(r["source_ids"]) if r["status"] == "answer" else []}})

    def data(self, rows):
        return {"corpus_sha256": self.c.sha256, "observations": rows}

    def run_cli(self, rows, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "obs.json"
            path.write_text(json.dumps(self.data(rows)))
            return subprocess.run([sys.executable, "-m", "asof_guard", "suite",
                                   "examples/corpus.json", str(path), "--format", "junit", *args],
                                  cwd=ROOT, capture_output=True, text=True)

    def parse_counts(self, xml, tests, failures):
        root = ET.fromstring(xml)
        suite = root.find("testsuite")
        self.assertEqual(root.tag, "testsuites")
        for element in (root, suite):
            self.assertEqual(element.get("tests"), str(tests))
            self.assertEqual(element.get("failures"), str(failures))
            self.assertEqual(element.get("errors"), "0")
        self.assertEqual(len(suite.findall("testcase")), tests)
        self.assertEqual(len(suite.findall("testcase/failure")), failures)
        return suite

    def test_full_suite(self):
        proc = self.run_cli(self.rows, "--require-complete")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        suite = self.parse_counts(proc.stdout, len(self.rows), 0)
        self.assertEqual(suite.find("./properties/property[@name='corpus_sha256']").get("value"), self.c.sha256)
        self.assertEqual(suite.find("./properties/property[@name='coverage.complete']").get("value"), "true")

    def test_missing_only_still_fails(self):
        proc = self.run_cli(self.rows[:-2], "--require-complete")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        suite = self.parse_counts(proc.stdout, len(self.rows), 2)
        self.assertTrue(all(f.get("message") == "MISSING_OBSERVATION" for f in suite.findall("testcase/failure")))

    def test_empty_complete_suite(self):
        proc = self.run_cli([], "--require-complete")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.parse_counts(proc.stdout, len(self.rows), len(self.rows))

    def test_unexpected_observation(self):
        extra = {"query": Query.from_dict({"fact": "unknown", "effective_on": "2026-01-01",
                                             "known_on": "2026-01-01"}).as_dict(),
                 "response": {"status": "abstain", "source_ids": []}}
        proc = self.run_cli(self.rows + [extra], "--require-complete")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        suite = self.parse_counts(proc.stdout, len(self.rows) + 2, 1)
        self.assertEqual(suite.find("testcase/failure").get("message"), "UNEXPECTED_OBSERVATION")

    def test_wrong_evidence_without_value_leak(self):
        row = next(r for r in self.rows if r["response"]["status"] == "answer")
        wrong = {**row, "response": {**row["response"], "source_ids": ["sensitive-source<&>"]}}
        proc = self.run_cli([wrong])
        self.assertEqual(proc.returncode, 1, proc.stderr)
        suite = self.parse_counts(proc.stdout, 1, 1)
        self.assertIn("UNKNOWN_CITATION", suite.find("testcase/failure").get("message"))
        self.assertNotIn("sensitive-source", proc.stdout)
        self.assertNotIn(row["query"]["fact"], proc.stdout)

    def test_repeat_trials_unique(self):
        xml = junit_xml(grade_suite(self.c, self.data([self.rows[0]] * 3)))
        suite = self.parse_counts(xml, 3, 0)
        self.assertEqual(len({x.get("name") for x in suite.findall("testcase")}), 3)

    def test_invalid_input_no_xml(self):
        proc = self.run_cli([self.rows[0]] * 2, "--require-complete")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("duplicate observed query", proc.stderr)

    def test_deterministic_render(self):
        report = grade_suite(self.c, self.data(self.rows), require_complete=True)
        self.assertEqual(junit_xml(report), junit_xml(report))
