"""ToolSlice optional integration preserves actual evidence, never fabricates it."""
import importlib.util
import json
from pathlib import Path
import unittest

from asof_guard import CaptureError

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("toolslice"),"optional released ToolSlice package")
class CrossProjectTests(unittest.TestCase):
    def test_replay_with_and_without_source_ids(self):
        from examples.cross_project.replay import capture_pipeline
        for relative, kind, total, raw_bytes, preserved_bytes, bad_passes in [
            ("examples/corpus.json","integer",36,32188,2020,11),
            ("examples/pep719/corpus.json","string",132,178030,10082,78),
        ]:
            rows=json.loads((ROOT/relative).read_text())
            raw=capture_pipeline(rows,value_type=kind,mode="raw")
            good=capture_pipeline(rows,value_type=kind,mode="preserve")
            bad=capture_pipeline(rows,value_type=kind,mode="value-only")
            self.assertEqual(raw["bytes"]["output_bytes"],raw_bytes)
            self.assertEqual(good["bytes"]["output_bytes"],preserved_bytes)
            self.assertEqual(good["passed"],total)
            self.assertEqual(bad["passed"],bad_passes)
            self.assertEqual(bad["value_correct"],total)
            self.assertEqual(bad["correct_value_wrong_evidence"],total-bad_passes)
            self.assertTrue(all(r["coverage_complete"] for r in (raw,good,bad)))

    def test_budget_failure_does_not_fabricate_response(self):
        from examples.cross_project.replay import capture_pipeline
        rows=json.loads((ROOT/"examples/corpus.json").read_text())
        with self.assertRaises(CaptureError) as exc:
            capture_pipeline(rows,value_type="integer",mode="preserve",max_bytes=1)
        self.assertEqual(exc.exception.reason,"CALL_FAILED")
