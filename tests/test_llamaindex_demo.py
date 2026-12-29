"""Run actual LlamaIndex in-memory retrieval, without model calls."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from asof_guard import Corpus, grade_suite

ROOT = Path(__file__).resolve().parents[1]


def has_core():
    try:
        return importlib.util.find_spec("llama_index.core") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(has_core(), "optional LlamaIndex core")
class LlamaIndexTests(unittest.TestCase):
    def test_both_fixtures_on_actual_framework(self):
        from examples.llamaindex_demo import capture
        for path, total, flawed, values in [
            ("examples/corpus.json", 36, 15, 27),
            ("examples/pep719/corpus.json", 132, 72, 96),
        ]:
            rows = json.loads((ROOT / path).read_text())
            corpus = Corpus.from_json(rows)
            for mode, passes, correct_values in [(False, flawed, values), (True, total,total)]:
                with self.subTest(path=path,mode=mode):
                    # Ensure candidate capture does not use the oracle.
                    with patch.object(Corpus,"decide",side_effect=AssertionError("oracle called")), \
                         patch("socket.socket.connect",side_effect=AssertionError("network connection attempted")):
                        observations = capture(rows, point_in_time=mode)
                    report = grade_suite(corpus, observations, require_complete=True)
                    self.assertTrue(report["coverage"]["complete"])
                    self.assertEqual(report["summary"], {"total":total,"passed":passes,
                        "value_correct":correct_values,"evidence_correct":passes})

    def test_half_open_cutoff_and_ambiguity(self):
        from examples.llamaindex_demo import build_index, retrieve
        rows = json.loads((ROOT/"examples/corpus.json").read_text())
        q={"fact":"refund_days","effective_on":"2026-02-10","known_on":"2026-03-14"}
        index=build_index(Corpus.from_json(rows))
        self.assertEqual(retrieve(index,q,point_in_time=True)["source_ids"],["refund-v1"])
        self.assertEqual(retrieve(index,{**q,"known_on":"2026-03-15"},point_in_time=True)["source_ids"],["refund-v1-closed"])
        self.assertEqual(retrieve(index,{**q,"known_on":"2025-11-30"},point_in_time=True)["status"],"abstain")
        ambiguous=build_index(Corpus.from_json([*rows,{**rows[0],"source_id":"overlap"}]))
        self.assertEqual(retrieve(ambiguous,q,point_in_time=True),{"status":"abstain","source_ids":[]})

    def test_cli_complete_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"observations.json"
            for mode,expected in [("effective-only",1),("as-of",0)]:
                captured=subprocess.run([sys.executable,"-m","examples.llamaindex_demo","--mode",mode],
                    cwd=ROOT,capture_output=True,check=True)
                path.write_bytes(captured.stdout)
                result=subprocess.run([sys.executable,"-m","asof_guard","suite","examples/corpus.json",
                    str(path),"--require-complete"],cwd=ROOT,capture_output=True)
                self.assertEqual(result.returncode,expected,result.stderr)
                self.assertTrue(json.loads(result.stdout)["coverage"]["complete"])
