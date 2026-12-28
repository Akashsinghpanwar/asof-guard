"""Generation schema regressions; optional standards-based validator."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from asof_guard import Corpus, Query, grade, response_schema

ROOT = Path(__file__).resolve().parents[1]
try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None


class SchemaExportTests(unittest.TestCase):
    def test_fresh_schema_and_cli(self):
        s = response_schema()
        s["oneOf"].clear()
        self.assertEqual(len(response_schema()["oneOf"]), 2)
        output = subprocess.check_output(
            [sys.executable, "-m", "asof_guard", "response-schema"], cwd=ROOT
        )
        self.assertEqual(json.loads(output), response_schema())

    @unittest.skipUnless(Draft202012Validator, "optional jsonschema")
    def test_structural_cases_and_grader_independence(self):
        schema = response_schema()
        Draft202012Validator.check_schema(schema)
        v = Draft202012Validator(schema)
        valid = [
            {"status": "answer", "value": x, "source_ids": ["refund-v1"]}
            for x in [30, 1.5, True, "text", ""]
        ] + [{"status": "abstain", "value": None, "source_ids": []}]
        invalid = [
            {"status": "answer", "value": None, "source_ids": ["v"]},
            {"status": "answer", "value": [], "source_ids": ["v"]},
            {"status": "answer", "value": 30, "source_ids": []},
            {"status": "answer", "value": 30, "source_ids": ["v", "v"]},
            {"status": "answer", "value": 30, "source_ids": [" v"]},
            {"status": "answer", "value": 30, "source_ids": ["v\n"]},
            {"status": "answer", "value": 30, "source_ids": [""]},
            {"status": "abstain", "value": 30, "source_ids": []},
            {"status": "abstain", "value": None, "source_ids": ["v"]},
            {"status": "abstain", "source_ids": []},
            {"status": "abstain", "value": None, "source_ids": [], "extra": 1},
        ]
        for obj in valid:
            with self.subTest(obj=obj):
                self.assertTrue(v.is_valid(obj))
        for obj in invalid:
            with self.subTest(obj=obj):
                self.assertFalse(v.is_valid(obj))
        corpus = Corpus.from_json(json.loads((ROOT / "examples/corpus.json").read_text()))
        q = Query.from_dict({"fact": "refund_days", "effective_on": "2026-01-01",
                             "known_on": "2026-03-14"})
        wrong = {"status": "answer", "value": 30, "source_ids": ["refund-v1-closed"]}
        self.assertTrue(v.is_valid(wrong))
        result = grade(corpus, q, wrong)
        self.assertTrue(result["value_ok"])
        self.assertFalse(result["evidence_ok"])
        # Keep prior grader diagnostics instead of tightening accepted inputs.
        missing = {"status": "answer", "value": 30, "source_ids": []}
        self.assertIn("MISSING_CITATION", grade(corpus, q, missing)["issues"])

    @unittest.skipUnless(Draft202012Validator, "optional jsonschema")
    def test_frozen_actual_completions(self):
        v = Draft202012Validator(response_schema())
        from examples.local_llm_demo import SCHEMA
        old = Draft202012Validator(SCHEMA)
        all_count = old_valid = new_valid = 0
        for mode in ("as-of", "effective-only"):
            audit = json.loads((ROOT / "examples/local_model_audit" / (mode + ".json")).read_text())
            for row in audit["results"]:
                obj = json.loads(row["completion"]["content"])
                all_count += 1
                old_valid += old.is_valid(obj)
                new_valid += v.is_valid(obj)
        self.assertEqual((all_count, old_valid, new_valid), (12, 12, 1))
