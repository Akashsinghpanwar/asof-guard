"""Regression for the small self-contained starter copied into other repos."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, grade_suite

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

    def test_workflow_pins_published_release(self):
        text = (START / "workflow.yml").read_text()
        self.assertIn("asof-guard.git@v0.2.0", text)
        self.assertIn("Akashsinghpanwar/asof-guard@bf76a341e1f2145605577b441ac90bd3f081582a", text)
        self.assertIn("asof-regression/run_capture.py", text)
        self.assertIn("asof-regression/corpus.json", text)
