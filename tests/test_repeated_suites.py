"""Strict per-query repeated-trial coverage and stability regressions."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, ContractError, capture_suite, grade_repeated_suites, make_query_plan
from examples.repeated.replay import capture_trials
from examples.retrieval_demo import retrieve

ROOT = Path(__file__).resolve().parents[1]


class RepeatedSuiteTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT / "examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.rows)

    def test_high_mean_accuracy_cannot_mask_one_wrong_citation(self):
        trials = capture_trials(self.rows, inject_failure=True)
        report = grade_repeated_suites(self.corpus, trials, expected_trials=3)
        self.assertTrue(report["coverage_complete"])
        self.assertFalse(report["all_passed"])
        self.assertEqual(report["summary"],
                         {"total":108,"passed":107,"value_correct":108,"evidence_correct":107})
        self.assertEqual(report["stability"],
                         {"always_passed":35,"never_passed":0,"intermittent_full":1,
                          "intermittent_value":0,"intermittent_evidence":1})
        failed = [r for r in report["cases"] if r["failed_trials"]]
        self.assertEqual(len(failed),1)
        self.assertEqual(failed[0]["failed_trials"],[2])
        self.assertEqual(failed[0]["passed"],2)

    def test_complete_correct_and_missing_coverage(self):
        trials = capture_trials(self.rows, inject_failure=False)
        good = grade_repeated_suites(self.corpus,trials,expected_trials=3)
        self.assertTrue(good["all_passed"])
        self.assertEqual(good["stability"]["always_passed"],36)
        missing_trial = grade_repeated_suites(self.corpus,trials[:-1],expected_trials=3)
        self.assertFalse(missing_trial["coverage_complete"])
        self.assertIsNone(missing_trial["stability"])
        self.assertIsNone(missing_trial["cases"])
        trials[1]["observations"].pop()
        missing_case = grade_repeated_suites(self.corpus,trials,expected_trials=3)
        self.assertFalse(missing_case["coverage_complete"])
        self.assertEqual(len(missing_case["trial_results"][1]["coverage"]["missing_case_ids"]),1)
        self.assertIsNone(missing_case["stability"])

    def test_custom_plan_duplicate_digest_and_bounds(self):
        queries = json.loads((ROOT / "examples/custom_queries.json").read_text())
        plan = make_query_plan(self.corpus,queries)
        def run():
            return capture_suite(self.corpus,lambda q:retrieve(self.rows,q,point_in_time=True),query_plan=plan)
        trials=[run(),run()]
        self.assertTrue(grade_repeated_suites(self.corpus,trials,expected_trials=2,query_plan=plan)["all_passed"])
        for expected, limit in [(1,100),(True,100),(2,5)]:
            with self.assertRaises(ContractError):
                grade_repeated_suites(self.corpus,trials,expected_trials=expected,
                                      query_plan=plan,max_observations=limit)
        bad = deepcopy(trials)
        bad[0]["observations"].append(bad[0]["observations"][0])
        with self.assertRaises(ContractError):
            grade_repeated_suites(self.corpus,bad,expected_trials=2,query_plan=plan)
        bad = deepcopy(trials)
        bad[1]["corpus_sha256"]="different"
        with self.assertRaises(ContractError):
            grade_repeated_suites(self.corpus,bad,expected_trials=2,query_plan=plan)

    def test_cli_exact_trial_count(self):
        with tempfile.TemporaryDirectory() as td:
            paths=[]
            for i, trial in enumerate(capture_trials(self.rows,inject_failure=False)):
                p=Path(td)/f"{i}.json"
                p.write_text(json.dumps(trial)); paths.append(str(p))
            for selected,code in [(paths,0),(paths[:-1],1),([],1),(paths+paths,2),([paths[0]]*3,2)]:
                result = subprocess.run([sys.executable,"-m","asof_guard","repeat-suite",
                                         "examples/corpus.json",*selected,"--trials","3","--require-capture-id"],
                                        cwd=ROOT,capture_output=True)
                self.assertEqual(result.returncode,code,result.stderr)
                if code == 2:
                    self.assertEqual(result.stdout, b"")
                    self.assertIn(b"duplicate trial capture_id", result.stderr)
                else:
                    self.assertEqual(json.loads(result.stdout)["all_passed"],code==0)

    def test_same_capture_cannot_masquerade_as_multiple_trials(self):
        trials = capture_trials(self.rows, inject_failure=False)
        good = grade_repeated_suites(self.corpus, trials, expected_trials=3,
                                     require_capture_id=True)
        self.assertTrue(good["all_passed"])
        self.assertEqual(good["tagged_trials"], 3)
        self.assertNotIn(trials[0]["capture_id"], json.dumps(good))
        for required in (False, True):
            with self.assertRaisesRegex(ContractError, "duplicate trial capture_id"):
                grade_repeated_suites(self.corpus, [trials[0], deepcopy(trials[0]), trials[2]],
                                     expected_trials=3, require_capture_id=required)

    def test_legacy_mode_is_explicit_and_strict_refuses_missing_or_bad_id(self):
        trials = capture_trials(self.rows, inject_failure=False)
        del trials[0]["capture_id"]
        legacy = grade_repeated_suites(self.corpus, trials, expected_trials=3)
        self.assertTrue(legacy["all_passed"])
        self.assertEqual(legacy["tagged_trials"], 2)
        self.assertFalse(legacy["require_capture_id"])
        with self.assertRaisesRegex(ContractError, "requires an acquisition-time"):
            grade_repeated_suites(self.corpus, trials, expected_trials=3, require_capture_id=True)
        trials[0]["capture_id"] = "not-a-capture"
        with self.assertRaises(ContractError):
            grade_repeated_suites(self.corpus, trials, expected_trials=3)
        with self.assertRaises(ContractError):
            grade_repeated_suites(self.corpus, trials, expected_trials=3, require_capture_id="yes")
