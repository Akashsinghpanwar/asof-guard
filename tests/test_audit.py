"""Preflight reference evidence without calling an application or model."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, ContractError, audit_corpus

ROOT=Path(__file__).resolve().parents[1]
RAW=json.loads((ROOT/"examples/corpus.json").read_text())


class CorpusAuditTests(unittest.TestCase):
    def test_frozen_fixtures_counts_and_scope(self):
        for path,cases,answerable in [("examples/corpus.json",36,25),
                                      ("examples/pep719/corpus.json",132,54)]:
            corpus=Corpus.from_json(json.loads((ROOT/path).read_text()))
            result=audit_corpus(corpus)
            self.assertEqual(result["boundary_cases"],cases)
            self.assertEqual(result["decision_counts"],{"ELIGIBLE_SOURCE":answerable,
                             "NO_ELIGIBLE_SOURCE":cases-answerable,"AMBIGUOUS_SOURCE":0})
            self.assertTrue(result["unambiguous"])
            self.assertEqual(result["ambiguous_cases"],[])
            self.assertEqual(result["corpus_sha256"],corpus.sha256)

    def test_equal_value_overlaps_are_not_silent(self):
        corpus=Corpus.from_json([*RAW,{**RAW[0],"source_id":"duplicate-version"}])
        report=audit_corpus(corpus)
        self.assertFalse(report["unambiguous"])
        self.assertGreater(report["decision_counts"]["AMBIGUOUS_SOURCE"],0)
        self.assertEqual(report["decision_counts"]["AMBIGUOUS_SOURCE"],len(report["ambiguous_cases"]))
        self.assertTrue(all(set(row)=={"case_id","query","source_ids"} for row in report["ambiguous_cases"]))
        self.assertTrue(all(set(row["source_ids"])=={"refund-v1","duplicate-version"}
                            for row in report["ambiguous_cases"]))
        self.assertEqual(report,audit_corpus(Corpus(list(reversed(corpus.records)))))

    def test_empty_and_limit_fail_before_report(self):
        for corpus,limit in [(Corpus([]),100),(Corpus.from_json(RAW),35)]:
            with self.assertRaises(ContractError):
                audit_corpus(corpus,limit=limit)

    def test_cli_strict_ambiguity_and_limit_exit_codes(self):
        cmd=[sys.executable,"-m","asof_guard","audit"]
        clean=subprocess.run(cmd+["examples/corpus.json","--require-unambiguous"],cwd=ROOT,capture_output=True)
        self.assertEqual(clean.returncode,0,clean.stderr)
        self.assertTrue(json.loads(clean.stdout)["unambiguous"])
        limited=subprocess.run(cmd+["examples/corpus.json","--limit","35"],cwd=ROOT,capture_output=True)
        self.assertEqual(limited.returncode,2)
        self.assertEqual(limited.stdout,b"")
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"ambiguous.json"
            path.write_text(json.dumps([*RAW,{**RAW[0],"source_id":"duplicate-version"}]))
            for flags,expected in [([],0),(["--require-unambiguous"],1)]:
                result=subprocess.run(cmd+[str(path),*flags],cwd=ROOT,capture_output=True)
                self.assertEqual(result.returncode,expected,result.stderr)
                self.assertFalse(json.loads(result.stdout)["unambiguous"])
