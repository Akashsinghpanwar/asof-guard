"""Copyable strict release starter, exact failure and report semantics."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, grade_context_suite, compare_context_suites, ContractError

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / "examples/strict_starter"
PIN = "2eef3156a2f434d6dd2fd8616a66b4baf61801bf"
WHEEL = "https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.4.0/asof_guard-0.4.0-py3-none-any.whl#sha256=3bc5f0ffed44621415f8c815f68bee21052c4053ce18c2216df640c7447e5de6"


class StrictStarterTests(unittest.TestCase):
    def test_copyable_captures_and_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "starter"
            shutil.copytree(START, path)
            corpusfile = path / "corpus.json"
            corpus = Corpus.from_json(json.loads(corpusfile.read_text()))
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            captures = {}
            for mode, flags in (("clean", []), ("leak", ["--contaminated"])):
                subprocess.run([sys.executable, "run_capture.py", mode, *flags],
                               cwd=path, env=env, capture_output=True, check=True)
                obs, ctx = [json.loads((path / mode / name).read_text())
                            for name in ("observations.json", "contexts.json")]
                captures[mode] = obs, ctx
                report = grade_context_suite(corpus, obs, ctx,
                                             require_known_context=True, require_capture_id=True)
                self.assertEqual(report["summary"]["base_passed"], 8)
                self.assertEqual(report["summary"]["citations_in_context"], 8)
                self.assertEqual(report["summary"]["passed"], 8 if mode == "clean" else 2)
                self.assertTrue(report["matched_capture_id"])
                self.assertTrue(report["observation_coverage"]["complete"])
                self.assertTrue(report["context_coverage"]["complete"])
                codes = [r["issues"] for r in report["results"] if not r["passed"]]
                self.assertEqual(codes, [] if mode == "clean" else [["FUTURE_CONTEXT_KNOWLEDGE"]] * 6)
            old, oldctx = captures["clean"]
            new, newctx = captures["leak"]
            self.assertEqual(old["observations"], new["observations"])
            self.assertNotEqual(old["capture_id"], new["capture_id"])
            cmp = compare_context_suites(corpus, old, oldctx, new, newctx,
                                        require_known_context=True, require_capture_id=True)
            self.assertFalse(cmp["no_regressions"])
            self.assertEqual(cmp["transitions"]["knowledge"]["regressed"], 6)
            for key in ("value", "evidence", "context"):
                self.assertEqual(cmp["transitions"][key]["regressed"], 0)
            with self.assertRaises(ContractError):
                grade_context_suite(corpus, old, newctx, require_capture_id=True)
            swapped = subprocess.run([sys.executable, "-m", "asof_guard", "context-suite",
                                     "corpus.json", "clean/observations.json", "leak/contexts.json",
                                     "--require-known-context", "--require-capture-id"],
                                    cwd=path, env=env, capture_output=True)
            self.assertEqual((swapped.returncode, swapped.stdout), (2, b""))
            before = (path / "clean/contexts.json").read_bytes()
            retry = subprocess.run([sys.executable,"run_capture.py","clean","--contaminated"],
                                   cwd=path, env=env, capture_output=True)
            self.assertNotEqual(retry.returncode, 0)
            self.assertEqual(before, (path / "clean/contexts.json").read_bytes())

    def test_workflow_pins_same_published_release(self):
        workflow = (START / "workflow.yml").read_text()
        self.assertIn(WHEEL, workflow)
        self.assertNotIn("git+https://", workflow)
        self.assertIn(WHEEL, (START / "README.md").read_text())
        ci = (ROOT / ".github/workflows/ci.yml").read_text()
        self.assertIn(WHEEL, ci)
        self.assertIn("uses: Akashsinghpanwar/asof-guard@" + PIN, ci)
        self.assertIn("uses: Akashsinghpanwar/asof-guard@" + PIN, workflow)
        self.assertIn("require-known-context: 'true'", workflow)
        self.assertIn("require-capture-id: 'true'", workflow)
        self.assertIn("markdown-report: asof-report.md", workflow)
        self.assertIn(PIN, (START / "README.md").read_text())
