import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, ContractError, Query, grade_suite

ROOT = Path(__file__).resolve().parents[1]


class SuiteTests(unittest.TestCase):
    def setUp(self):
        self.c = Corpus.from_json(json.loads((ROOT / "examples/corpus.json").read_text()))
        self.cases = self.c.cases()
        # Synthetic oracle responses for testing the evaluator, not a model benchmark.
        self.rows = [{"case_id": c["case_id"], "query": c["query"],
                      "response": {"status": c["expected"]["status"],
                                   "source_ids": c["expected"]["source_ids"] if c["expected"]["status"] == "answer" else [],
                                   "value": c["expected"]["value"]}} for c in self.cases]

    def data(self, rows):
        return {"corpus_sha256": self.c.sha256, "observations": rows}

    def run_cli(self, rows, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "observations.json"
            path.write_text(json.dumps(self.data(rows)))
            return subprocess.run([sys.executable, "-m", "asof_guard", "suite",
                                   "examples/corpus.json", str(path), *args],
                                  cwd=ROOT, capture_output=True, text=True)

    def test_complete_matrix(self):
        report = grade_suite(self.c, self.data(list(reversed(self.rows))), require_complete=True)
        self.assertTrue(report["coverage"]["complete"])
        self.assertEqual(report["coverage"]["covered"], len(self.cases))
        self.assertEqual(report["summary"]["passed"], len(self.cases))

    def test_missing_even_when_remaining_cases_pass(self):
        r = self.run_cli(self.rows[:-1], "--require-complete")
        self.assertEqual(r.returncode, 1, r.stderr)
        report = json.loads(r.stdout)
        self.assertEqual(report["summary"]["passed"], len(self.rows)-1)
        self.assertEqual(report["coverage"]["missing_case_ids"], [self.rows[-1]["case_id"]])

    def test_complete_cli_exit_zero(self):
        self.assertEqual(self.run_cli(self.rows, "--require-complete").returncode, 0)

    def test_empty_complete_suite_fails(self):
        r = self.run_cli([], "--require-complete")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(json.loads(r.stdout)["coverage"]["missing_case_ids"]), len(self.rows))

    def test_duplicate_queries_rejected_even_without_id(self):
        duplicate = {k: v for k, v in self.rows[0].items() if k != "case_id"}
        with self.assertRaisesRegex(ContractError, "duplicate observed query"):
            grade_suite(self.c, self.data([self.rows[0], duplicate]), require_complete=True)
        # Partial mode permits repeated trials of the same query.
        self.assertEqual(grade_suite(self.c, self.data([self.rows[0], duplicate]))["summary"]["total"], 2)

    def test_wrong_case_id(self):
        with self.assertRaisesRegex(ContractError, "case_id does not match"):
            grade_suite(self.c, self.data([{**self.rows[0], "case_id": "fake"}]))

    def test_extra_query_fails_complete(self):
        query = Query.from_dict({"fact": "other", "effective_on": "2026-01-01", "known_on": "2026-01-01"})
        extra = {"query": query.as_dict(), "response": {"status": "abstain", "source_ids": []}}
        r = self.run_cli(self.rows + [extra], "--require-complete")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["coverage"]["unexpected_case_ids"], [query.case_id])

    def test_full_coverage_not_enough_if_answer_wrong(self):
        rows = list(self.rows)
        idx = next(i for i, r in enumerate(rows) if r["response"]["status"] == "answer")
        rows[idx] = {**rows[idx], "response": {"status": "answer", "value": 999, "source_ids": ["fake"]}}
        r = self.run_cli(rows, "--require-complete")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(json.loads(r.stdout)["coverage"]["complete"])

    def test_case_limit(self):
        self.assertEqual(self.run_cli(self.rows, "--require-complete", "--limit", "1").returncode, 2)

    def test_empty_corpus_cannot_pass(self):
        empty = Corpus([])
        with self.assertRaisesRegex(ContractError, "nonempty boundary matrix"):
            grade_suite(empty, {"corpus_sha256": empty.sha256, "observations": []}, require_complete=True)

    def test_partial_custom_query_still_supported(self):
        report = grade_suite(self.c, self.data([self.rows[0]]))
        self.assertNotIn("coverage", report)
        self.assertEqual(report["summary"]["passed"], 1)

    def test_complete_policy_requires_explicit_boolean(self):
        # A missing/null or numeric setting from a config file must not
        # silently downgrade an exhaustive gate to a passing partial suite.
        partial = self.data([self.rows[0]])
        for flag in (None, 0, 1, "", "false", "true", [], {}):
            with self.subTest(flag=flag), self.assertRaisesRegex(ContractError, "require_complete must be boolean"):
                grade_suite(self.c, partial, require_complete=flag)
        self.assertNotIn("coverage", grade_suite(self.c, partial, require_complete=False))
        self.assertFalse(grade_suite(self.c, partial, require_complete=True)["coverage"]["complete"])
