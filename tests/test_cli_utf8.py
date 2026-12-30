"""Machine-facing CLI documents must not depend on the local code page."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from asof_guard import Corpus, capture_context_suite

ROOT = Path(__file__).resolve().parents[1]
FACT = "返金条件"
SOURCE = "文書-édition-1"
VALUE = "€30 ✅"
ROWS = [dict(source_id=SOURCE, fact=FACT, value=VALUE,
             effective_from="2026-01-01", known_from="2026-01-01")]
QUERY = dict(fact=FACT, effective_on="2026-02-01", known_on="2026-02-01")
ANSWER = dict(status="answer", value=VALUE, source_ids=[SOURCE])


class CliUtf8Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.corpus = Corpus.from_json(ROWS)
        observations, contexts = capture_context_suite(self.corpus, lambda q:
            {"response": ANSWER, "context_source_ids": [SOURCE]} if
            q["effective_on"] >= "2026-01-01" and q["known_on"] >= "2026-01-01" else
            {"response": {"status":"abstain","source_ids":[]}, "context_source_ids":[]})
        for name, data in (("corpus", ROWS), ("query", QUERY), ("response", ANSWER),
                           ("observations", observations), ("contexts", contexts)):
            (self.root / (name + ".json")).write_text(
                json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def invoke(self, *args, encoding):
        return subprocess.run([sys.executable, "-m", "asof_guard", *args],
                              cwd=self.root, capture_output=True,
                              env=dict(os.environ, PYTHONPATH=str(ROOT),
                                       PYTHONIOENCODING=encoding))

    def test_multilingual_json_under_legacy_and_replacing_codepages(self):
        for encoding in ("cp1252:strict", "ascii:replace", "utf-16:strict"):
            result = self.invoke("check", "corpus.json", "query.json",
                                 "response.json", encoding=encoding)
            self.assertEqual((result.returncode,result.stderr),(0,b""))
            data = json.loads(result.stdout.decode("utf-8"))
            self.assertTrue(data["passed"])
            self.assertEqual(data["expected"]["value"],VALUE)
            self.assertEqual(data["expected"]["source_ids"],[SOURCE])
            self.assertIn(VALUE.encode("utf-8"), result.stdout)
            cases = self.invoke("cases", "corpus.json", "--queries-only", encoding=encoding)
            self.assertEqual((cases.returncode,cases.stderr),(0,b""))
            self.assertEqual(json.loads(cases.stdout.decode("utf-8"))["cases"],
                             self.corpus.query_cases())

    def test_reports_are_consistent_under_utf16_stdout(self):
        args = ("context-suite", "corpus.json", "observations.json", "contexts.json")
        for fmt in ("junit", "markdown", "json"):
            normal = self.invoke(*args, "--format", fmt, encoding="utf-8")
            legacy = self.invoke(*args, "--format", fmt, encoding="utf-16")
            self.assertEqual((normal.returncode, legacy.returncode), (0,0))
            self.assertEqual(normal.stdout, legacy.stdout)
            if fmt == "junit":
                self.assertEqual(ET.fromstring(legacy.stdout).get("failures"),"0")
            elif fmt == "markdown":
                self.assertIn("**Result: PASS**",legacy.stdout.decode("utf-8"))
            else:
                self.assertTrue(json.loads(legacy.stdout.decode("utf-8"))["all_passed"])

    def test_wrong_unicode_citation_still_reports_grade_failure(self):
        (self.root/"response.json").write_text(json.dumps(
            dict(ANSWER, source_ids=["不存在❌"]), ensure_ascii=False), encoding="utf-8")
        result = self.invoke("check","corpus.json","query.json","response.json",
                             encoding="cp1252:strict")
        self.assertEqual((result.returncode,result.stderr),(1,b""))
        report = json.loads(result.stdout.decode("utf-8"))
        self.assertFalse(report["passed"])
        self.assertIn("UNKNOWN_CITATION",report["issues"])
