"""Actual Haystack filtering and PromptBuilder evidence replay; no generators."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from asof_guard import Corpus, grade_context_suite, compare_context_suites

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("haystack") is not None, "optional Haystack SDK")
class HaystackTests(unittest.TestCase):
    def test_both_fixtures_and_fixed_answers_with_real_framework(self):
        from examples.haystack_demo import capture
        for path, total, flawed, values, stale in [
            ("examples/corpus.json",36,15,27,20),
            ("examples/pep719/corpus.json",132,72,96,84),
        ]:
            rows=json.loads((ROOT/path).read_text()); corpus=Corpus.from_json(rows)
            traces={}
            for mode, ordinary, correct_values, combined in [
                ("effective-only",flawed,values,flawed), ("as-of",total,total,total),
                ("stale-context",total,total,stale),
            ]:
                with self.subTest(path=path,mode=mode):
                    with patch.object(Corpus,"decide",side_effect=AssertionError("oracle called")), \
                         patch("socket.socket.connect",side_effect=AssertionError("network disabled")):
                        obs, ctx=capture(rows,mode=mode)
                    report=grade_context_suite(corpus,obs,ctx)
                    self.assertTrue(report["observation_coverage"]["complete"])
                    self.assertTrue(report["context_coverage"]["complete"])
                    self.assertEqual(report["summary"]["base_passed"],ordinary)
                    self.assertEqual(report["summary"]["value_correct"],correct_values)
                    self.assertEqual(report["summary"]["passed"],combined)
                    traces[mode]=(obs,ctx)
            self.assertEqual(traces["as-of"][0],traces["stale-context"][0])
            paired=compare_context_suites(corpus,*traces["as-of"],*traces["stale-context"])
            self.assertFalse(paired["no_regressions"])
            self.assertEqual(paired["transitions"]["context"]["regressed"],total-stale)
            self.assertEqual(paired["transitions"]["evidence"]["regressed"],0)

    def test_exact_cutoff_ambiguous_and_actual_prompt_ids(self):
        from examples.haystack_demo import build_pipeline, retrieve, render_context, PromptBuilder
        rows=json.loads((ROOT/"examples/corpus.json").read_text())
        q={"fact":"refund_days","effective_on":"2026-02-10","known_on":"2026-03-14"}
        pipe,total=build_pipeline(Corpus.from_json(rows))
        builder=PromptBuilder(template="{{ cards | tojson }}",required_variables=["cards"])
        cards=render_context(builder,retrieve(pipe,total,q,point_in_time=True))
        self.assertEqual(cards,[{"source_id":"refund-v1","fact":"refund_days","value":30}])
        corrected=render_context(builder,retrieve(pipe,total,{**q,"known_on":"2026-03-15"},point_in_time=True))
        self.assertEqual(corrected[0]["source_id"],"refund-v1-closed")
        self.assertEqual(retrieve(pipe,total,{**q,"known_on":"2025-11-30"},point_in_time=True),[])
        ambiguous,n=build_pipeline(Corpus.from_json([*rows,{**rows[0],"source_id":"overlap"}]))
        self.assertEqual(retrieve(ambiguous,n,q,point_in_time=True),[])
        # Deliberately remove IDs inside the actual prompt template, not the answer.
        faulty=PromptBuilder(template='[{"fact":"refund_days","value":30}]',required_variables=[])
        self.assertNotIn("source_id",render_context(faulty, retrieve(pipe,total,q,point_in_time=True))[0])

    def test_cli_exit_codes_and_complete_paired_capture(self):
        for mode,code,result in [("effective-only",1,15),("as-of",0,36),("stale-context",1,20)]:
            with self.subTest(mode=mode):
                proc=subprocess.run([sys.executable,"-m","examples.haystack_demo","--mode",mode],
                                    cwd=ROOT,capture_output=True,text=True)
                self.assertEqual(proc.returncode,code,proc.stderr)
                self.assertEqual(json.loads(proc.stdout)["summary"]["passed"],result)
        with tempfile.TemporaryDirectory() as tmp:
            paths=Path(tmp)
            for mode in ("as-of","stale-context"):
                captured=subprocess.run([sys.executable,"-m","examples.haystack_demo","--mode",mode,"--capture"],
                                        cwd=ROOT,capture_output=True,check=True,text=True)
                pair=json.loads(captured.stdout)
                for key in ("observations","contexts"):
                    (paths/f"{mode}-{key}.json").write_text(json.dumps(pair[key]))
            proc=subprocess.run([sys.executable,"-m","asof_guard","compare-context","examples/corpus.json",
                                 *[str(paths/f"{mode}-{key}.json") for mode in ("as-of","stale-context") for key in ("observations","contexts")],
                                 "--format","markdown"],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(proc.returncode,1,proc.stderr)
            self.assertIn("| Context membership | 0 | 16 | 20 |",proc.stdout)
