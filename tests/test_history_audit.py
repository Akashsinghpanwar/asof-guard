"""Frozen-cutoff audits catch trusted-manifest history rewrites."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from asof_guard import Corpus, ContractError, audit_history
from examples.pep719.history_audit import audit_archive

ROOT = Path(__file__).resolve().parents[1]


class HistoryAuditTests(unittest.TestCase):
    def setUp(self):
        p = ROOT / "examples/delta"
        self.old = json.loads((p / "before.json").read_text())
        self.new = json.loads((p / "after.json").read_text())
        self.previous = Corpus.from_json(self.old)
        self.retained = [*self.new, self.old[1]]

    def test_later_correction_preserves_prior_decisions(self):
        report = audit_history(self.previous, Corpus.from_json(self.retained),
                               known_through="2026-03-14")
        self.assertTrue(report["history_preserved"])
        self.assertEqual(report["queries_checked"], 6)
        self.assertEqual(report["changes"], [])
        # Including the new publication day changes the selected citation,
        # although the actual answer value is unchanged.
        extended = audit_history(self.previous, Corpus.from_json(self.retained),
                                 known_through="2026-03-15")
        self.assertFalse(extended["history_preserved"])
        self.assertTrue(all(x["changed_fields"] == ["source_ids"] for x in extended["changes"]))

    def test_deleted_record_and_same_id_rewrite(self):
        report = audit_history(self.previous, Corpus.from_json(self.new), known_through="2026-03-14")
        self.assertEqual(report["changed_decisions"], 2)
        self.assertEqual({r["query"]["fact"] for r in report["changes"]}, {"notice_days"})
        modified = [{**r,"value":31} if r["source_id"] == "refund-old" else r
                    for r in self.retained]
        report = audit_history(self.previous, Corpus.from_json(modified), known_through="2026-03-14")
        self.assertEqual(report["changed_decisions"], 2)
        self.assertTrue(all(r["changed_fields"] == ["value"] for r in report["changes"]))
        self.assertIn("2026-03-14", {r["query"]["known_on"] for r in report["changes"]})

    def test_limit_no_changes_and_invalid_cutoff(self):
        same = audit_history(self.previous, self.previous, known_through="2026-03-14")
        self.assertEqual(same["queries_checked"],0)
        self.assertTrue(same["history_preserved"])
        with self.assertRaises(ContractError):
            audit_history(self.previous, Corpus.from_json(self.new), known_through="2026-03-14", limit=3)
        with self.assertRaises(ContractError):
            audit_history(self.previous, self.previous, known_through="invalid")

    def test_real_archive_prefixes(self):
        rows = json.loads((ROOT/"examples/pep719/corpus.json").read_text())
        report = audit_archive(rows)
        self.assertEqual([(x["queries_checked"],x["changed_decisions"])
                          for x in report["archive_prefixes"]], [(36,0),(60,0),(84,0),(108,0)])
        self.assertEqual(report["latest_only_manifest"]["changed_decisions"],48)
        self.assertFalse(report["latest_only_manifest"]["history_preserved"])

    def test_cli_fail_and_unchanged(self):
        base = [sys.executable, "-m", "asof_guard", "audit-history",
                "examples/delta/before.json"]
        for path, code in [("examples/delta/after.json",1),("examples/delta/before.json",0)]:
            run = subprocess.run(base+[path,"--known-through","2026-03-14"],cwd=ROOT,capture_output=True)
            self.assertEqual(run.returncode,code,run.stderr)
            self.assertEqual(json.loads(run.stdout)["history_preserved"],code==0)
