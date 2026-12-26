import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from asof_guard import Corpus, grade_suite
from examples.pep719.replay import capture

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT/"examples/pep719/corpus.json"


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.corpus=Corpus.from_json(json.loads(CORPUS.read_text()))

    def test_archive_replay_summary_and_coverage(self):
        latest=grade_suite(self.corpus,capture(False),require_complete=True)
        asof=grade_suite(self.corpus,capture(True),require_complete=True)
        self.assertTrue(latest["coverage"]["complete"])
        self.assertTrue(asof["coverage"]["complete"])
        self.assertEqual(latest["summary"],{"total":132,"passed":72,"value_correct":96,"evidence_correct":72})
        self.assertEqual(asof["summary"],{"total":132,"passed":132,"value_correct":132,"evidence_correct":132})
        self.assertEqual(sum(r["value_ok"] and not r["evidence_ok"] for r in latest["results"]),24)

    def test_cli_capture_then_grade(self):
        with tempfile.TemporaryDirectory() as tmp:
            obs=Path(tmp)/"observations.json"
            for mode,code in [("latest",1),("as-of",0)]:
                with self.subTest(mode=mode):
                    r=subprocess.run([sys.executable,"-m","examples.pep719.replay","--mode",mode],
                                     cwd=ROOT,capture_output=True,check=True)
                    obs.write_bytes(r.stdout)
                    graded=subprocess.run([sys.executable,"-m","asof_guard","suite",str(CORPUS),str(obs),
                                           "--require-complete"],cwd=ROOT,capture_output=True)
                    self.assertEqual(graded.returncode,code,graded.stderr)
                    self.assertTrue(json.loads(graded.stdout)["coverage"]["complete"])
