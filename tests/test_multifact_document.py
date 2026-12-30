"""Verify same-value facts in a document cannot share a citation identity."""
import unittest

from asof_guard import Corpus, ContractError
from examples.multifact_document_demo import REFERENCE, CARDS, QUERIES, call_application, run


class MultiFactDocumentTests(unittest.TestCase):
    def test_document_level_ids_are_not_unique_fact_versions(self):
        # Reusing a parent document ID for different facts is ambiguous.
        duplicate = [{**row, "source_id": row["source_id"].split("/")[0]}
                     for row in REFERENCE]
        with self.assertRaisesRegex(ContractError, "duplicate source_id"):
            Corpus.from_json(duplicate)
        self.assertEqual({c["source_id"] for c in CARDS},
                         {r["source_id"] for r in REFERENCE})

    def test_complete_controlled_variants(self):
        results = run()
        # Value, correct citation, visible citation, known context, full pass.
        expected = {"clean": (4, 4, 4, 4, 4),
                    "wrong-fact": (4, 0, 4, 4, 0),
                    "document-only": (4, 0, 0, 4, 0),
                    "future-sibling": (4, 4, 4, 2, 2),
                    "missing-card": (4, 4, 0, 4, 0)}
        for mode, counts in expected.items():
            with self.subTest(mode=mode):
                item = results[mode]
                self.assertTrue(item["coverage"])
                self.assertEqual(item["summary"]["total"], 4)
                self.assertEqual(tuple(item["summary"][key] for key in
                    ("value_correct", "evidence_correct", "citations_in_context",
                     "known_context_passed", "passed")), counts)
        self.assertIn("WRONG_FACT", results["wrong-fact"]["issues"])
        self.assertIn("UNKNOWN_CITATION", results["document-only"]["issues"])
        self.assertIn("FUTURE_CONTEXT_KNOWLEDGE", results["future-sibling"]["issues"])
        self.assertIn("CITATION_NOT_IN_CONTEXT", results["missing-card"]["issues"])

    def test_fixed_answers_and_independent_capture(self):
        for query in QUERIES:
            clean = call_application(query, "clean")
            future = call_application(query, "future-sibling")
            missing = call_application(query, "missing-card")
            self.assertEqual(clean["response"], future["response"])
            self.assertEqual(clean["response"], missing["response"])
            citation, = clean["response"]["source_ids"]
            self.assertIn(citation, clean["context_source_ids"])
            self.assertNotIn(citation, missing["context_source_ids"])
            self.assertEqual(len(future["context_source_ids"]),
                             3 if query["known_on"] == "2026-03-14" else 2)
