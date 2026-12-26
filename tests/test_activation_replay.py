"""Regression tests for active revision changes and rollback provenance."""
import json
from pathlib import Path
import unittest

from asof_guard import Corpus, Query, grade, grade_suite
from examples.activation.replay import capture, retrieve

HERE = Path(__file__).resolve().parents[1] / "examples/activation"


class ActivationReplayTests(unittest.TestCase):
    def setUp(self):
        self.events = json.loads((HERE / "events.json").read_text())
        self.corpus = Corpus.from_json(json.loads((HERE / "corpus.json").read_text()))

    def query(self, cutoff):
        return {"fact": "return_days", "effective_on": "2026-01-01", "known_on": cutoff}

    def test_failed_index_does_not_activate_and_rollback_has_new_episode(self):
        for cutoff, source_id in [("2026-01-10", "manual-v1@a1"),
                                  ("2026-02-09", "manual-v1@a1"),
                                  ("2026-02-10", "manual-v2@a2"),
                                  ("2026-03-01", "manual-v2@a2"),
                                  ("2026-03-09", "manual-v2@a2"),
                                  ("2026-03-10", "manual-v1@a3")]:
            with self.subTest(cutoff=cutoff):
                q = self.query(cutoff)
                response = retrieve(self.events, q, as_of=True)
                self.assertEqual(response, {"status": "answer", "value": 30,
                                            "source_ids": [source_id]})
                self.assertTrue(grade(self.corpus, Query.from_dict(q), response)["evidence_ok"])

    def test_before_first_activation_abstains(self):
        self.assertEqual(retrieve(self.events, self.query("2026-01-09"), as_of=True),
                         {"status": "abstain", "source_ids": []})

    def test_rollback_id_is_not_a_historical_citation_even_if_revision_matches(self):
        q = self.query("2026-01-10")
        result = grade(self.corpus, Query.from_dict(q), retrieve(self.events, q, as_of=False))
        self.assertTrue(result["value_ok"])
        self.assertFalse(result["evidence_ok"])
        self.assertIn("FUTURE_KNOWLEDGE", result["issues"])

    def test_complete_boundary_replay(self):
        bad = grade_suite(self.corpus, capture(False), require_complete=True)
        good = grade_suite(self.corpus, capture(True), require_complete=True)
        self.assertTrue(bad["coverage"]["complete"])
        self.assertTrue(good["coverage"]["complete"])
        self.assertEqual(bad["summary"], {"total": 12, "passed": 7,
                                        "value_correct": 11, "evidence_correct": 7})
        self.assertEqual(good["summary"], {"total": 12, "passed": 12,
                                         "value_correct": 12, "evidence_correct": 12})
