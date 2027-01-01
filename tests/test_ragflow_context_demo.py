"""Fixture-only tests of RAGFlow retrieval-response-shaped context capture."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import unittest

from asof_guard import ContractError
from examples.ragflow_context_demo import fixture, pack_chunks, context_ids, replay

ROOT = Path(__file__).resolve().parents[1]


class RagflowContextDemoTests(unittest.TestCase):
    def test_faults_are_detected_despite_same_scripted_values_and_citations(self):
        clean, faulty = replay("clean"), replay("faulty")
        for name in clean:
            self.assertTrue(clean[name]["all_passed"])
            self.assertEqual(clean[name]["summary"]["passed"], 4)
            self.assertEqual(faulty[name]["summary"]["value_correct"], 4)
            self.assertEqual(faulty[name]["summary"]["evidence_correct"], 4)
            self.assertEqual(faulty[name]["summary"]["citations_in_context"], 4)
        self.assertTrue(faulty["membership"]["all_passed"])
        self.assertEqual(faulty["knowledge"]["summary"]["passed"], 2)
        self.assertEqual(faulty["eligible"]["summary"]["passed"], 1)
        issues = [r["issues"] for r in faulty["eligible"]["results"]]
        self.assertEqual(issues, [
            ["FUTURE_CONTEXT_KNOWLEDGE", "INELIGIBLE_FACT_CONTEXT"],
            ["INELIGIBLE_FACT_CONTEXT"], [],
            ["FUTURE_CONTEXT_KNOWLEDGE", "INELIGIBLE_FACT_CONTEXT"],
        ])

    def test_identity_bytes_and_complete_packed_rows(self):
        chunks, registry = fixture()
        first = chunks["refund-original"]
        second = dict(first, id="chunk-second", content="second piece ☀")
        k = (second["dataset_id"], second["document_id"], second["id"])
        registry[k] = ("refund-original", sha256(second["content"].encode()).hexdigest())
        # Multiple chunks can refer to one version. Only the IDs deduplicate.
        envelope = {"code": 0, "data": {"chunks": [first, second], "total": 17}}
        packed = pack_chunks(envelope, registry)
        self.assertEqual([c["content"] for c in json.loads(packed)],
                         [first["content"], second["content"]])
        self.assertEqual(context_ids(packed), ["refund-original"])
        self.assertEqual(context_ids(pack_chunks({"code": 0, "data": {"chunks": []}},
                                                registry)), [])
        # Returned document metadata must not overwrite trusted identity.
        foreign = dict(first, document_metadata={"source_id": "refund-corrected"})
        self.assertEqual(context_ids(pack_chunks({"code": 0, "data": {"chunks": [foreign]}},
                                                registry)), ["refund-original"])

    def test_invalid_or_unregistered_retrieval_refuses_without_partial_result(self):
        chunks, registry = fixture()
        base = chunks["refund-original"]
        for bad in ({"code": 102, "data": {"chunks": []}},
                    {"code": False, "data": {"chunks": []}},
                    {"code": 0, "data": {}},
                    {"code": 0, "data": {"chunks": None}},
                    {"code": 0, "data": {"chunks": [base, base]}},
                    {"code": 0, "data": {"chunks": [base, dict(base, id="unknown")]}},
                    {"code": 0, "data": {"chunks": [dict(base, dataset_id="other")]}},
                    {"code": 0, "data": {"chunks": [dict(base, document_id="other")]}},
                    {"code": 0, "data": {"chunks": [dict(base, content="changed despite same ID")]}},
                    {"code": 0, "data": {"chunks": [dict(base, content=1)]}},
                    {"code": 0, "data": {"chunks": [dict(base, id=None)]}},
                    {"code": 0, "data": {"chunks": [dict(base, content="\ud800")]}}):
            with self.subTest(payload=bad):
                with self.assertRaises(ContractError):
                    pack_chunks(bad, registry)

    def test_cli_reports_only_aggregate_counts(self):
        for mode, code in (("clean", 0), ("faulty", 1)):
            p = subprocess.run([sys.executable, "-m", "examples.ragflow_context_demo",
                                "--mode", mode], cwd=ROOT, capture_output=True)
            self.assertEqual(p.returncode, code, p.stderr)
            data = json.loads(p.stdout)
            self.assertEqual(data["membership"]["passed"], 4)
            self.assertEqual(data["eligible"]["all_passed"], code == 0)
            for marker in ("refund-original", "support-new", "2026-", "fictional-dataset",
                           "corpus_sha256", "capture_id", "source_ids"):
                self.assertNotIn(marker, p.stdout.decode())
