"""The optional decoder target changes schema only, not retrieval or gold."""
import json
from pathlib import Path
import unittest

from asof_guard import ContractError
from examples.local_llm_demo import request_body, strict_fixture_schema

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "examples/corpus.json").read_text())
QUERY = {"fact":"refund_days","effective_on":"2026-01-01","known_on":"2026-03-14"}


class LocalSchemaModeTests(unittest.TestCase):
    def test_only_response_schema_changes(self):
        broad = request_body(RAW, QUERY, "as-of", "local")
        strict = request_body(RAW, QUERY, "as-of", "local", schema_mode="strict")
        self.assertNotEqual(broad.pop("response_format"), strict.pop("response_format"))
        self.assertEqual(broad, strict)
        self.assertNotIn("refund-v", json.dumps(strict_fixture_schema()))
        with self.assertRaises(ContractError):
            request_body(RAW, QUERY, "as-of", "local", schema_mode="unknown")

    def test_schema_branch_invariants(self):
        schema = strict_fixture_schema()
        answer, abstain = schema["oneOf"]
        for branch, status, value_type, count in [(answer,"answer","integer",1),
                                                   (abstain,"abstain","null",0)]:
            self.assertEqual(branch["properties"]["status"], {"const":status})
            self.assertEqual(branch["properties"]["value"], {"type":value_type})
            self.assertEqual(branch["properties"]["source_ids"]["minItems"],count)
            self.assertEqual(branch["properties"]["source_ids"]["maxItems"],count)
            self.assertEqual(set(branch["required"]), {"status","value","source_ids"})
            self.assertFalse(branch["additionalProperties"])

    def test_frozen_paired_audits_regrade_exactly(self):
        from examples.verify_local_audit import verify
        from examples.local_llm_demo import SCHEMA
        import hashlib
        audit = ROOT / "examples/local_schema_audit"
        provenance = json.loads((audit / "provenance.json").read_text())
        for name, schema in [("broad", SCHEMA), ("strict", strict_fixture_schema())]:
            self.assertEqual(provenance["configuration"]["schema_sha256"][name],
                             hashlib.sha256(json.dumps(schema,sort_keys=True,separators=(",",":")).encode()).hexdigest())
        for schema, mode, expected in [("broad","as-of",(6,2,4,1)),
                                       ("broad","effective-only",(6,2,4,0)),
                                       ("strict","as-of",(6,6,0,1)),
                                       ("strict","effective-only",(6,6,0,1))]:
            with self.subTest(schema=schema,mode=mode):
                report = json.loads((audit / f"{schema}-{mode}.json").read_text())
                self.assertEqual(report["schema_mode"],schema)
                self.assertEqual(report["mode"],mode)
                summary = verify(report,RAW)
                self.assertEqual(tuple(summary[k] for k in ("attempted","valid","invalid","passed")),expected)
                self.assertTrue(all(r["completion"]["finish_reason"]=="stop" for r in report["results"]))
                if schema=="broad":
                    original=json.loads((ROOT/"examples/local_model_audit"/f"{mode}.json").read_text())
                    self.assertEqual(report["results"],original["results"])
                else:
                    self.assertEqual([json.loads(r["completion"]["content"]) for r in report["results"]],
                                     [{"status":"abstain","value":None,"source_ids":[]}]*6)

    def test_structural_compliance_is_not_answer_accuracy(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional jsonschema")
        schema = strict_fixture_schema()
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for target, expected in [("broad",1),("strict",12)]:
            observed=[]
            for mode in ("as-of","effective-only"):
                report=json.loads((ROOT/"examples/local_schema_audit"/f"{target}-{mode}.json").read_text())
                observed.extend(json.loads(r["completion"]["content"]) for r in report["results"])
            self.assertEqual(sum(validator.is_valid(r) for r in observed),expected)
