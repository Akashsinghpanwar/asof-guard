"""Regression for the small self-contained starter copied into other repos."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, grade_suite, grade_context_suite

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / "examples/starter"


class StarterTests(unittest.TestCase):
    def test_copyable_scripts_pass_and_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "starter"
            shutil.copytree(START, path)
            corpus = Corpus.from_json(json.loads((path / "corpus.json").read_text()))
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            for flags, passes in [([], 8), (["--latest-only"], 5)]:
                result = subprocess.run([sys.executable, "run_capture.py", *flags],
                                        cwd=path, env=env, capture_output=True, check=True)
                report = grade_suite(corpus, json.loads(result.stdout), require_complete=True)
                self.assertEqual(report["summary"]["passed"], passes)
                self.assertTrue(report["coverage"]["complete"])

    def test_context_starter_same_answer_different_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "starter"
            shutil.copytree(START, path)
            corpus = Corpus.from_json(json.loads((path / "corpus.json").read_text()))
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            first = None
            for mode, passes in [("eligible", 8), ("latest", 6), ("removed-ids", 5)]:
                subprocess.run([sys.executable, "run_context_capture.py", mode, "--mode", mode],
                               cwd=path, env=env, capture_output=True, check=True)
                observations = json.loads((path / mode / "observations.json").read_text())
                contexts = json.loads((path / mode / "contexts.json").read_text())
                if first is None:
                    first = observations
                self.assertEqual(first, observations)
                report = grade_context_suite(corpus, observations, contexts)
                self.assertEqual(report["summary"]["base_passed"], 8)
                self.assertEqual(report["summary"]["passed"], passes)
                self.assertTrue(report["context_coverage"]["complete"])
                self.assertTrue(report["observation_coverage"]["complete"])
            # Do not mix old and new files after accidentally reusing a directory.
            prior = (path / "eligible" / "contexts.json").read_bytes()
            retry = subprocess.run([sys.executable, "run_context_capture.py", "eligible",
                                    "--mode", "removed-ids"],
                                   cwd=path, env=env, capture_output=True)
            self.assertNotEqual(retry.returncode, 0)
            self.assertEqual((path / "eligible" / "contexts.json").read_bytes(), prior)

    def test_workflow_pins_published_release(self):
        text = (START / "workflow.yml").read_text()
        self.assertIn("asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee", text)
        self.assertIn("Akashsinghpanwar/asof-guard@ec06563041c0696f52bf2348aa136ede614dcbf7", text)
        self.assertIn("asof-regression/run_context_capture.py", text)
        self.assertIn("asof-regression/corpus.json", text)
        self.assertIn("contexts: captured/contexts.json", text)
