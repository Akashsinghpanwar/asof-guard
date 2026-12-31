"""Independently acquired context pairs must not average away intermittent leakage."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, ContractError, grade_repeated_context_suites, make_query_plan
from examples.repeated.context_replay import capture_trials, TARGET

ROOT = Path(__file__).resolve().parents[1]


class RepeatedContextTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT/"examples/corpus.json").read_text())
        self.corpus = Corpus.from_json(self.rows)
        self.trials = capture_trials(self.rows, inject_failure=True)

    def grade(self, trials=None, **kwargs):
        return grade_repeated_context_suites(self.corpus, self.trials if trials is None else trials,
                                             expected_trials=3, **kwargs)

    def test_one_uncited_future_leak_hides_in_all_ordinary_passes(self):
        self.assertEqual(self.trials[0][0]["observations"], self.trials[1][0]["observations"])
        self.assertTrue(self.grade()["all_passed"])
        result = self.grade(require_known_context=True)
        self.assertTrue(result["coverage_complete"])
        self.assertFalse(result["all_passed"])
        self.assertEqual(result["summary"], {
            "total":108, "value_correct":108, "evidence_correct":108,
            "citations_in_context":108, "base_passed":108,
            "passed":107, "known_context_passed":107,
        })
        self.assertEqual(result["stability"], {
            "always_passed":35, "never_passed":0, "intermittent_full":1,
            "intermittent_value":0, "intermittent_evidence":0,
            "intermittent_membership":0, "intermittent_knowledge":1,
        })
        failed = [row for row in result["cases"] if row["failed_trials"]]
        self.assertEqual(len(failed),1)
        self.assertEqual(failed[0]["query"],TARGET)
        self.assertEqual(failed[0]["failed_trials"],[2])
        self.assertNotIn(self.trials[0][0]["capture_id"],json.dumps(result))
        self.assertTrue(self.grade(capture_trials(self.rows,inject_failure=False),
                                   require_known_context=True)["all_passed"])

    def test_missing_trials_and_either_coverage_never_report_stability(self):
        for pairs in ([], self.trials[:-1], self.trials + capture_trials(self.rows,inject_failure=False)):
            r = self.grade(pairs)
            self.assertFalse(r["coverage_complete"])
            self.assertFalse(r["all_passed"])
            self.assertIsNone(r["stability"])
            self.assertIsNone(r["cases"])
        for pos, field in ((0,"observations"),(1,"contexts")):
            pairs = deepcopy(self.trials)
            pairs[1][pos][field].pop()
            r = self.grade(pairs)
            self.assertFalse(r["coverage_complete"])
            self.assertIsNone(r["cases"])

    def test_membership_intermittence_independent_of_knowledge(self):
        pairs = capture_trials(self.rows,inject_failure=False)
        row = next(r for r in pairs[1][1]["contexts"] if r["source_ids"])
        row["source_ids"] = []
        r = self.grade(pairs,require_known_context=True)
        self.assertEqual(r["summary"]["base_passed"],108)
        self.assertEqual(r["summary"]["passed"],107)
        self.assertEqual(r["stability"]["intermittent_membership"],1)
        self.assertEqual(r["stability"]["intermittent_knowledge"],0)

    def test_contract_and_bounds(self):
        a,b,c = self.trials
        for pairs in ([a,a,c], [(a[0],b[1]),b,c], [(a[0],),b,c], [None,b,c]):
            with self.assertRaises(ContractError):
                self.grade(pairs)
        pairs = deepcopy(self.trials)
        for artifact in pairs[0]:
            del artifact["capture_id"]
        with self.assertRaises(ContractError):
            self.grade(pairs)
        with self.assertRaisesRegex(ContractError,"max_rows"):
            self.grade(max_rows=215)
        self.assertEqual(self.grade(max_rows=216)["observed_rows"],216)
        duplicate = deepcopy(self.trials)
        duplicate[0][1]["contexts"].append(duplicate[0][1]["contexts"][0])
        with self.assertRaisesRegex(ContractError,"max_rows"):
            self.grade(duplicate,max_rows=216)
        with self.assertRaises(ContractError):
            self.grade(duplicate)
        for kwargs in ({"require_known_context":1},{"max_rows":True}):
            with self.assertRaises(ContractError):
                self.grade(**kwargs)

    def test_exact_custom_plan_and_cli(self):
        plan = make_query_plan(self.corpus,[TARGET])
        pairs = capture_trials(self.rows,inject_failure=True,query_plan=plan)
        report = self.grade(pairs,query_plan=plan,require_known_context=True)
        self.assertEqual(report["expected_rows"],6)
        self.assertEqual(report["summary"]["passed"],2)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            paths = []
            for i,pair in enumerate(pairs):
                for kind,artifact in zip(("obs","ctx"),pair):
                    path = d/f"{i}-{kind}.json"
                    path.write_text(json.dumps(artifact));paths.append(str(path))
            planfile=d/"plan.json";planfile.write_text(json.dumps(plan))
            base = [sys.executable,"-m","asof_guard","repeat-context","examples/corpus.json"]
            for selected,code,flags in ((paths,0,[]),(paths,1,["--require-known-context"]),
                                        (paths[:-2],1,[]),(paths[:-1],2,[]),
                                        (paths[:2]*3,2,[]),
                                        ([paths[0],paths[3],*paths[2:]],2,[])):
                r = subprocess.run(base+selected+["--trials","3","--plan",str(planfile)]+flags,
                                   cwd=ROOT,capture_output=True)
                self.assertEqual(r.returncode,code,r.stderr)
                if code==2:
                    self.assertEqual(r.stdout,b"")
                else:
                    self.assertEqual(json.loads(r.stdout)["all_passed"],code==0)

    def test_aggregate_markdown_strict_and_redacted(self):
        from asof_guard import repeated_context_markdown_summary
        report = self.grade(require_known_context=True)
        md = repeated_context_markdown_summary(report)
        self.assertIn("**Result: FAIL**", md)
        self.assertIn("| Ordinary value + evidence passes | 108 |", md)
        self.assertIn("| Combined passes | 107 |", md)
        self.assertIn("| 2 | 0 | 0 | 0 | 0 | 35 / 36 |", md)
        self.assertIn("| Intermittent known-by-cutoff context | 1 |", md)
        for marker in (self.trials[0][0]["capture_id"], report["corpus_sha256"],
                       report["cases"][0]["case_id"]):
            self.assertNotIn(marker, md)
        # Even an arbitrary unexpected ID containing Markdown/HTML is omitted.
        pairs = deepcopy(self.trials)
        row = pairs[0][1]["contexts"][0]
        row["case_id"] = "<script>PRIVATE_UNEXPECTED_CASE</script>"
        partial = self.grade(pairs, require_known_context=True)
        md = repeated_context_markdown_summary(partial)
        self.assertIn("Coverage: incomplete.", md)
        self.assertIn("| 1 | 0 | 0 | 1 | 1 |", md)
        self.assertIn("Not computed:", md)
        self.assertNotIn("PRIVATE_UNEXPECTED_CASE", md)
        self.assertNotIn("Intermittent combined pass", md)
        empty = repeated_context_markdown_summary(self.grade([]))
        self.assertIn("**Result: FAIL**", empty)
        self.assertIn("Capture pairs: 0 / 3 expected.", empty)
        self.assertIn("Not computed:", empty)
        self.assertNotIn("Intermittent known-by-cutoff context", empty)
        clean = repeated_context_markdown_summary(self.grade(
            capture_trials(self.rows, inject_failure=False), require_known_context=True))
        self.assertIn("**Result: PASS**", clean)
        self.assertIn("| Always passed | 36 |", clean)

    def test_markdown_cli_preserves_exit_codes_and_json_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i,pair in enumerate(self.trials):
                for j,artifact in enumerate(pair):
                    path = Path(tmp)/f"{i}-{j}.json"
                    path.write_text(json.dumps(artifact))
                    paths.append(str(path))
            base = [sys.executable, "-m", "asof_guard", "repeat-context",
                    "examples/corpus.json"]
            for selected, flags, expected in (
                (paths, [], 0), (paths, ["--require-known-context"], 1),
                (paths[:-2], [], 1), (paths[:-1], [], 2),
                (paths[:2]*3, [], 2),
            ):
                args = base + selected + ["--trials", "3"] + flags
                original = subprocess.run(args, cwd=ROOT, capture_output=True)
                md = subprocess.run(args+["--format", "markdown"], cwd=ROOT, capture_output=True)
                self.assertEqual(original.returncode, expected, original.stderr)
                self.assertEqual(md.returncode, expected, md.stderr)
                if expected == 2:
                    self.assertEqual(md.stdout, b"")
                else:
                    self.assertEqual(json.loads(original.stdout)["all_passed"], expected == 0)
                    self.assertIn(b"**Result: PASS**" if expected==0 else b"**Result: FAIL**",
                                  md.stdout)
