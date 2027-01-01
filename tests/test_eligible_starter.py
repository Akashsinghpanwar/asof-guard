"""Test the copyable SQLite policy example against independently authored cases."""
import unittest
from asof_guard import Corpus, grade_context_suite
from examples.eligible_starter.run_capture import REFERENCE, CASES, capture

class TestEligibleStarter(unittest.TestCase):
    def test_same_answers_different_context(self):
        corpus = Corpus.from_json(REFERENCE)
        baseline = None
        capture_ids = set()
        for mode, known, eligible in (("clean", 6, 6), ("stale", 6, 1), ("future", 1, 0)):
            with self.subTest(mode=mode):
                plan, obs, ctx = capture(mode)
                expected = {(day, cutoff): (value, source) for day, cutoff, value, source in CASES}
                for row in obs["observations"]:
                    query, response = row["query"], row["response"]
                    value, source = expected[(query["effective_on"], query["known_on"])]
                    self.assertEqual(response["status"], "answer" if source else "abstain")
                    self.assertEqual(response.get("value"), value)
                    self.assertEqual(response["source_ids"], [source] if source else [])
                if baseline is None:
                    baseline = obs["observations"]
                self.assertEqual(obs["observations"], baseline)
                self.assertEqual(obs["capture_id"], ctx["capture_id"])
                self.assertNotIn(obs["capture_id"], capture_ids)
                capture_ids.add(obs["capture_id"])
                self.assertTrue(all("currency-note" in r["source_ids"] for r in ctx["contexts"]))
                for opt, passes in (("require_known_context", known), ("require_eligible_fact_context", eligible)):
                    report = grade_context_suite(corpus, obs, ctx, query_plan=plan,
                                                 require_capture_id=True, **{opt: True})
                    self.assertEqual(report["summary"]["base_passed"], 6)
                    self.assertEqual(report["summary"]["passed"], passes)
                    self.assertEqual(report["all_passed"], passes == 6)


class TestCopyableEligibleWorkflow(unittest.TestCase):
    def test_frozen_inputs_and_action_gate(self):
        import json
        import os
        from pathlib import Path
        import shutil
        import subprocess
        import sys
        import tempfile
        from xml.etree import ElementTree as ET

        root = Path(__file__).resolve().parents[1]
        starter = root / "examples/eligible_starter"
        workflow = (starter / "workflow.yml").read_text(encoding="utf-8")
        self.assertIn("Akashsinghpanwar/asof-guard@3b76a6a24e10acc9181370745fe32a6945db5f89", workflow)
        self.assertIn("#sha256=c0ef359ac1ab4f0c249f5ab124a456d7f89a252e45f02b247db49963113ec3cb", workflow)
        env_map = {
            "CORPUS": ("corpus", "asof-regression/corpus.json"),
            "QUERY_PLAN": ("query-plan", "asof-regression/plan.json"),
            "OBSERVATIONS": ("observations", "captured/observations.json"),
            "CONTEXTS": ("contexts", "captured/contexts.json"),
            "REQUIRE_ELIGIBLE_FACT_CONTEXT": ("require-eligible-fact-context", "true"),
            "REQUIRE_CAPTURE_ID": ("require-capture-id", "true"),
            "REPORT": ("report", "asof-report.xml"),
            "MARKDOWN_REPORT": ("markdown-report", "asof-report.md"),
        }
        for key, value in env_map.values():
            self.assertRegex(workflow, rf"(?m)^          {key}: '?{value}'?$")
        self.assertEqual(json.loads((starter / "corpus.json").read_text()), REFERENCE)
        self.assertEqual(json.loads((starter / "plan.json").read_text()), capture("clean")[0])
        for mode, expected_rc, expected_failed in (
            ("clean", 0, 0), ("stale", 1, 5), ("future", 1, 6),
            ("missing", 1, 2), ("wrong-corpus", 2, None),
        ):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                dest = work / "asof-regression"
                shutil.copytree(starter, dest)
                env = {**os.environ, "PYTHONPATH": str(root)}
                subprocess.run([sys.executable, "asof-regression/run_capture.py", "captured",
                                "--mode", mode if mode in ("stale", "future") else "clean"],
                               cwd=work, env=env, check=True)
                if mode == "missing":
                    # Candidate removes a case from even its own emitted plan;
                    # the checked-in plan still requires all six.
                    for name, key in (("plan.json", "cases"), ("observations.json", "observations"),
                                      ("contexts.json", "contexts")):
                        path = work / "captured" / name
                        data = json.loads(path.read_text())
                        data[key].pop()
                        path.write_text(json.dumps(data))
                if mode == "wrong-corpus":
                    path = work / "captured/observations.json"
                    data = json.loads(path.read_text())
                    data["corpus_sha256"] = "0" * 64
                    path.write_text(json.dumps(data))
                env.update(GITHUB_WORKSPACE=tmp, ASOF_LIMIT="10000")
                env.update({f"ASOF_{key}": value for key, (_, value) in env_map.items()})
                p = subprocess.run([sys.executable, "-I", str(root / ".github/asof_action.py")],
                                   cwd=work, env=env, capture_output=True, text=True)
                self.assertEqual(p.returncode, expected_rc, p.stderr)
                if expected_failed is None:
                    self.assertFalse((work / "asof-report.xml").exists())
                    self.assertFalse((work / "asof-report.md").exists())
                else:
                    report = ET.parse(work / "asof-report.xml").getroot()
                    self.assertEqual(report.get("tests"), "7" if mode == "missing" else "6")
                    if mode == "missing":
                        self.assertEqual({f.get("message") for f in report.findall(".//failure")},
                                         {"MISSING_OBSERVATION", "MISSING_CONTEXT"})
                    self.assertEqual(report.get("failures"), str(expected_failed))
                    self.assertTrue((work / "asof-report.md").is_file())
