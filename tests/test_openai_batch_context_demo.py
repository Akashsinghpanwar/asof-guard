"""Copyable offline provider envelopes and separately recorded context roundtrip."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OpenAIBatchContextDemoTests(unittest.TestCase):
    def command(self, *args):
        return subprocess.run([sys.executable,"-m","asof_guard",*map(str,args)],
                              cwd=ROOT,capture_output=True)

    def test_both_fixtures_full_cli_and_mixed_capture_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            for fixture, count, strict in (("refund",36,6),("pep719",132,24)):
                results = {}
                for mode in ("clean","leak"):
                    path=Path(tmp)/f"{fixture}-{mode}"
                    cmd=[sys.executable,"-m","examples.openai_batch_context_demo",str(path),"--fixture",fixture]
                    generated=subprocess.run(cmd+(["--contaminated"] if mode=="leak" else []),
                                             cwd=ROOT,capture_output=True,check=True)
                    capture_id=generated.stdout.decode().strip()
                    self.assertEqual(capture_id,(path/"capture-id.txt").read_text().strip())
                    corpus=path/"corpus.json"
                    plan=json.loads((path/"batch-plan.json").read_text())
                    self.assertEqual(plan["capture_id"],capture_id)
                    by_id={c["custom_id"]:c["case_id"] for c in plan["cases"]}
                    rendered=[json.loads(line) for line in (path/"rendered-inputs.jsonl").read_text().splitlines()]
                    logged={r["case_id"]:r["source_ids"] for r in map(json.loads,(path/"context-rows.jsonl").read_text().splitlines())}
                    self.assertEqual(len(rendered),count)
                    for row in rendered:
                        self.assertEqual(logged[by_id[row["custom_id"]]],
                                         [c["source_id"] for c in json.loads(row["input"])["evidence"]])
                    responses=self.command("openai-batch-import",corpus,path/"provider-output.jsonl",
                                           "--run-id","offline-replay","--capture-id",capture_id)
                    contexts=self.command("assemble-context",corpus,path/"context-rows.jsonl",
                                          "--capture-id",capture_id)
                    self.assertEqual((responses.returncode,contexts.returncode),(0,0))
                    obs,ctx=path/"observations.json",path/"contexts.json"
                    obs.write_bytes(responses.stdout); ctx.write_bytes(contexts.stdout)
                    flags=["--require-known-context","--require-capture-id"]
                    graded=self.command("context-suite",corpus,obs,ctx,*flags)
                    self.assertEqual(graded.returncode,0 if mode=="clean" else 1,graded.stderr)
                    report=json.loads(graded.stdout)
                    self.assertEqual(report["summary"]["base_passed"],count)
                    self.assertEqual(report["summary"]["citations_in_context"],count)
                    self.assertEqual(report["summary"]["passed"],count if mode=="clean" else strict)
                    self.assertTrue(report["matched_capture_id"])
                    results[mode]=(obs,ctx)
                    # A retry cannot overwrite the original acquisition.
                    retry=subprocess.run(cmd,cwd=ROOT,capture_output=True)
                    self.assertEqual(retry.returncode,2)
                    self.assertEqual((path/"capture-id.txt").read_text().strip(),capture_id)
                clean,cleanctx=results["clean"]; leak,leakctx=results["leak"]
                self.assertEqual(json.loads(clean.read_text())["observations"],json.loads(leak.read_text())["observations"])
                refused=self.command("context-suite",corpus,clean,leakctx,*flags)
                self.assertEqual((refused.returncode,refused.stdout),(2,b""))
                compare=self.command("compare-context",corpus,clean,cleanctx,leak,leakctx,*flags)
                self.assertEqual(compare.returncode,1,compare.stderr)
                self.assertEqual(json.loads(compare.stdout)["transitions"]["knowledge"]["regressed"],count-strict)
