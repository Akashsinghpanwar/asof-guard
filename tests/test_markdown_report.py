"""Check summary status, coverage, redaction, determinism and CLI exit codes."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, grade_suite, markdown_summary
from examples.retrieval_demo import capture

ROOT = Path(__file__).resolve().parents[1]


class MarkdownReportTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.rows)
        self.good = capture(self.rows, point_in_time=True)
        self.bad = capture(self.rows, point_in_time=False)

    def render(self, data, complete=True):
        return markdown_summary(grade_suite(self.corpus, data, require_complete=complete))

    def test_full_and_failed_summary(self):
        summary = self.render(self.good)
        self.assertIn("**Result: PASS**", summary)
        self.assertIn("| Full passes | 36 |", summary)
        self.assertIn("Coverage: complete.", summary)
        failed = self.render(self.bad)
        self.assertIn("**Result: FAIL**", failed)
        self.assertIn("| Correct value, incorrect evidence | 12 |", failed)
        self.assertIn("| Correct values | 27 |", failed)
        self.assertIn("| Correct evidence | 15 |", failed)
        self.assertIn(self.corpus.sha256, failed)
        self.assertEqual(failed, self.render(self.bad))

    def test_missing_and_partial_never_marked_full_pass(self):
        subset = {**self.good, "observations": self.good["observations"][:-1]}
        report = self.render(subset)
        self.assertIn("**Result: FAIL**", report)
        self.assertIn("| Missing | 1 |", report)
        self.assertIn("Coverage: incomplete.", report)
        report = self.render(subset, complete=False)
        self.assertIn("**Result: PASS (observations only)**", report)
        self.assertIn("Not checked.", report)
        empty = self.render({**self.good, "observations": []})
        self.assertIn("**Result: FAIL**", empty)
        self.assertIn("| Missing | 36 |", empty)

    def test_unexpected_and_private_values_not_rendered(self):
        event = {"query": {"fact": "private-fact-<script>", "effective_on": "2026-01-01",
                          "known_on": "2026-01-03"},
                 "response": {"status": "answer", "value": "private-value-<script>",
                              "source_ids": ["private-source-<script>"]}}
        report = self.render({**self.good, "observations": [*self.good["observations"], event]})
        self.assertIn("**Result: FAIL**", report)
        self.assertIn("| Unexpected | 1 |", report)
        for value in ("private-fact", "private-value", "private-source", "refund_days", "2026-01-03", "<script>"):
            self.assertNotIn(value, report)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "observations.json"
            cmd = [sys.executable, "-m", "asof_guard", "suite", "examples/corpus.json",
                   str(path), "--require-complete", "--format", "markdown"]
            for data, code in [(self.good, 0), (self.bad, 1),
                               ({**self.good, "observations": []}, 1),
                               ({**self.good, "corpus_sha256": "wrong"}, 2)]:
                with self.subTest(code=code):
                    path.write_text(json.dumps(data))
                    run = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(run.returncode, code, run.stderr)
                    if code == 2:
                        self.assertEqual(run.stdout, "")
                    else:
                        self.assertIn(f"**Result: {'PASS' if code == 0 else 'FAIL'}**", run.stdout)
