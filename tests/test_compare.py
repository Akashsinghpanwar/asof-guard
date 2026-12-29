import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, ContractError, compare_suites
from examples.retrieval_demo import capture

ROOT = Path(__file__).resolve().parents[1]


class CompareTests(unittest.TestCase):
    def setUp(self):
        rows = json.loads((ROOT / "examples/corpus.json").read_text())
        self.c = Corpus.from_json(rows)
        self.bad = capture(rows, point_in_time=False)
        self.good = capture(rows, point_in_time=True)

    def test_actual_improvements_and_reverse_regressions(self):
        report = compare_suites(self.c, self.bad, self.good)
        self.assertTrue(report["no_regressions"])
        self.assertEqual(report["transitions"], {
            "value": {"improved": 9, "regressed": 0, "unchanged": 27},
            "evidence": {"improved": 21, "regressed": 0, "unchanged": 15},
            "full": {"improved": 21, "regressed": 0, "unchanged": 15},
        })
        reverse = compare_suites(self.c, self.good, self.bad)
        self.assertFalse(reverse["no_regressions"])
        self.assertEqual(reverse["transitions"]["evidence"]["regressed"], 21)

    def test_no_regressions_does_not_mean_all_pass(self):
        report = compare_suites(self.c, self.bad, self.bad)
        self.assertTrue(report["no_regressions"])
        self.assertEqual(report["candidate"]["summary"]["passed"], 15)
        self.assertEqual(report["changed_cases"], [])

    def test_equal_aggregate_can_hide_distinct_case_regression(self):
        baseline, candidate = copy.deepcopy(self.good), copy.deepcopy(self.good)
        indices = [i for i, o in enumerate(baseline["observations"])
                   if o["response"]["status"] == "answer"]
        a, b = indices[:2]
        baseline["observations"][a]["response"]["source_ids"] = ["unknown"]
        candidate["observations"][b]["response"]["source_ids"] = ["unknown"]
        report = compare_suites(self.c, baseline, candidate)
        self.assertEqual(report["baseline"]["summary"], report["candidate"]["summary"])
        self.assertFalse(report["no_regressions"])
        self.assertEqual(report["transitions"]["evidence"]["improved"], 1)
        self.assertEqual(report["transitions"]["evidence"]["regressed"], 1)
        self.assertEqual(report["transitions"]["value"]["regressed"], 0)

    def test_component_regression_when_full_failure_unchanged(self):
        old, new = copy.deepcopy(self.good), copy.deepcopy(self.good)
        i = next(i for i, o in enumerate(old["observations"]) if o["response"]["status"] == "answer")
        old["observations"][i]["response"]["source_ids"] = ["unknown"]
        new["observations"][i]["response"]["value"] = 999999
        report = compare_suites(self.c, old, new)
        self.assertFalse(report["no_regressions"])
        self.assertEqual(report["transitions"]["full"]["regressed"], 0)
        self.assertEqual(report["transitions"]["value"]["regressed"], 1)
        self.assertEqual(report["transitions"]["evidence"]["improved"], 1)

    def test_incomplete_and_extra_fail_closed(self):
        short = copy.deepcopy(self.good)
        short["observations"].pop()
        for baseline, candidate in ((short, self.good), (self.good, short), (short, short)):
            report = compare_suites(self.c, baseline, candidate)
            self.assertFalse(report["comparable"])
            self.assertFalse(report["no_regressions"])
            self.assertIsNone(report["transitions"])
        extra = copy.deepcopy(self.good)
        extra["observations"].append({"query": {"fact": "other", "effective_on": "2026-01-01",
                                                 "known_on": "2026-01-01"},
                                      "response": {"status": "abstain", "source_ids": []}})
        self.assertFalse(compare_suites(self.c, self.good, extra)["comparable"])

    def test_duplicate_and_corpus_mismatch_rejected(self):
        duplicate = copy.deepcopy(self.good)
        duplicate["observations"].append(duplicate["observations"][0])
        with self.assertRaises(ContractError):
            compare_suites(self.c, self.good, duplicate)
        wrong = {**self.good, "corpus_sha256": "invalid"}
        with self.assertRaises(ContractError):
            compare_suites(self.c, wrong, self.good)

    def test_order_independent(self):
        reversed_good = {**self.good, "observations": list(reversed(self.good["observations"]))}
        self.assertEqual(compare_suites(self.c, self.bad, self.good),
                         compare_suites(self.c, self.bad, reversed_good))

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp)/"old.json", Path(tmp)/"new.json"
            for baseline, candidate, code in (
                (self.bad, self.good, 0), (self.good, self.bad, 1),
                (self.good, {**self.good, "observations": []}, 1),
                (self.good, {**self.good, "corpus_sha256": "wrong"}, 2),
            ):
                old.write_text(json.dumps(baseline))
                new.write_text(json.dumps(candidate))
                r = subprocess.run([sys.executable, "-m", "asof_guard", "compare",
                                    str(ROOT/"examples/corpus.json"), str(old), str(new)],
                                   cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(r.returncode, code, r.stderr)
                if code != 2:
                    self.assertEqual(json.loads(r.stdout)["no_regressions"], code == 0)

    def test_incremental_junit_redaction_and_cli(self):
        from asof_guard import comparison_junit_xml
        from xml.etree import ElementTree as ET
        report=compare_suites(self.c,self.bad,self.bad)
        root=ET.fromstring(comparison_junit_xml(report))
        self.assertEqual(root.get("tests"),"1")
        self.assertEqual(root.get("failures"),"0")
        self.assertEqual(root.find(".//property[@name='candidate.passed']").get("value"),"15")
        self.assertNotIn("refund_days",comparison_junit_xml(report))
        with tempfile.TemporaryDirectory() as tmp:
            old,new=Path(tmp)/"old.json",Path(tmp)/"new.json"
            old.write_text(json.dumps(self.good));new.write_text(json.dumps(self.bad))
            r=subprocess.run([sys.executable,"-m","asof_guard","compare","examples/corpus.json",
                              str(old),str(new),"--format","junit"],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(r.returncode,1,r.stderr)
            self.assertEqual(ET.fromstring(r.stdout).get("failures"),"21")

    def test_incremental_markdown_semantics_and_redaction(self):
        from asof_guard import comparison_markdown_summary
        def render(old, new, **kwargs):
            return comparison_markdown_summary(compare_suites(self.c, old, new, **kwargs))
        known = render(self.bad, self.bad)
        self.assertIn("**Result: PASS (no new regressions)**", known)
        self.assertIn("| Full passes | 15 | 15 |", known)
        self.assertIn("| Evidence | 0 | 0 | 36 |", known)
        self.assertIn("pre-existing failures may remain", known)
        self.assertIn("| Evidence | 21 | 0 | 15 |", render(self.bad, self.good))
        self.assertIn("| Evidence | 0 | 21 | 15 |", render(self.good, self.bad))
        old, new = copy.deepcopy(self.good), copy.deepcopy(self.good)
        a,b = [i for i,o in enumerate(old["observations"]) if o["response"]["status"] == "answer"][:2]
        old["observations"][a]["response"]["source_ids"] = ["PRIVATE-old|source"]
        new["observations"][b]["response"]["source_ids"] = ["PRIVATE-new|source"]
        swapped = render(old,new)
        self.assertIn("**Result: FAIL**", swapped)
        self.assertIn("| Full passes | 35 | 35 |", swapped)
        self.assertIn("| Evidence | 1 | 1 | 34 |", swapped)
        self.assertNotIn("PRIVATE-", swapped)
        self.assertNotIn("refund_days", swapped)
        for q in self.c.query_cases():
            self.assertNotIn(q["case_id"], swapped)
        short = copy.deepcopy(self.good)
        short["observations"].pop()
        incomplete = render(short, self.good)
        self.assertIn("**Result: FAIL**", incomplete)
        self.assertIn("| Baseline | 36 | 35 | 35 | 1 | 0 | incomplete |", incomplete)
        self.assertIn("No paired transitions computed", incomplete)
        self.assertNotIn("## Paired case transitions", incomplete)

    def test_incremental_markdown_cli_exit_codes(self):
        from asof_guard import comparison_markdown_summary
        with tempfile.TemporaryDirectory() as tmp:
            old,new=Path(tmp)/"old.json",Path(tmp)/"new.json"
            for baseline,candidate,code in (
                (self.bad,self.bad,0),(self.good,self.bad,1),
                (self.good,{**self.good,"observations":[]},1),
                (self.good,{**self.good,"corpus_sha256":"PRIVATE"},2),
            ):
                old.write_text(json.dumps(baseline));new.write_text(json.dumps(candidate))
                r=subprocess.run([sys.executable,"-m","asof_guard","compare","examples/corpus.json",
                                  str(old),str(new),"--format","markdown"],
                                 cwd=ROOT,capture_output=True,text=True)
                self.assertEqual(r.returncode,code,r.stderr)
                if code==2:
                    self.assertEqual(r.stdout,"")
                else:
                    self.assertEqual(r.stdout,comparison_markdown_summary(compare_suites(self.c,baseline,candidate)))
