"""Capture source IDs only from actual projected evidence cards."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("toolslice"),"optional released ToolSlice package")
class ContextProjectionTests(unittest.TestCase):
    def test_fixed_answers_mask_lost_context(self):
        from examples.cross_project.context_projection import context_projection
        for file,kind,total,raw_size,good_size,bad_passes in [
            ("examples/corpus.json","integer",36,31556,1388,11),
            ("examples/pep719/corpus.json","string",132,174658,6710,78),
        ]:
            rows=json.loads((ROOT/file).read_text())
            raw,good,bad=[context_projection(rows,value_type=kind,mode=m)
                          for m in ("raw","preserve","drop-id")]
            self.assertEqual(raw["payload_bytes"],raw_size)
            self.assertEqual(good["payload_bytes"],good_size)
            self.assertTrue(raw["all_passed"] and good["all_passed"])
            self.assertFalse(bad["all_passed"])
            self.assertEqual(bad["passed"],bad_passes)
            for report in (raw,good,bad):
                self.assertEqual(report["base_passed"],total)
                self.assertEqual(report["value_correct"],total)
                self.assertEqual(report["evidence_correct"],total)
                self.assertTrue(report["coverage_complete"])

    def test_projection_failure_aborts_before_grading(self):
        from examples.cross_project.context_projection import context_projection
        from toolslice import BudgetExceeded
        from unittest.mock import patch
        rows=json.loads((ROOT/"examples/corpus.json").read_text())
        with patch("examples.cross_project.context_projection.grade_context_suite") as grade:
            with self.assertRaises(BudgetExceeded):
                context_projection(rows,value_type="integer",mode="preserve",max_bytes=1)
            grade.assert_not_called()
