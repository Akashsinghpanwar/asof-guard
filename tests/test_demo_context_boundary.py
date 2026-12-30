"""Changing only the scripted response cannot change the input capture."""
from unittest.mock import patch
import unittest

from asof_guard.demo import (load_demo_corpus, context_demo_report,
                             knowledge_demo_report, retrieve, retrieve_cards,
                             context_ids, knowledge_cards)
from examples.context_replay import replay as replay_membership
from examples.context_knowledge_demo import replay as replay_knowledge


class DemoContextBoundaryTests(unittest.TestCase):
    def test_answer_only_mutation_does_not_manufacture_visible_ids(self):
        rows = load_demo_corpus()
        fabricated = {"status": "answer", "source_ids": ["fabricated-id"], "value": 30}
        # All original fixture queries still produce genuine cards; none
        # contains the invented citation. If capture reads response["source_ids"],
        # membership spuriously passes. This directly detects that regression.
        with patch("examples.context_replay.retrieve", return_value=fabricated):
            report = replay_membership(rows)
            for mode in ("eligible_context", "latest_context"):
                self.assertEqual(report[mode]["total"], 36)
                self.assertEqual(report[mode]["citations_in_context"], 0)
        with patch("examples.context_knowledge_demo.retrieve", return_value=fabricated):
            report = replay_knowledge(rows)
            self.assertEqual(report["strict"]["total"], 36)
            self.assertEqual(report["strict"]["citations_in_context"], 0)
            self.assertEqual(report["future_context_cases"], 30)
        with patch("asof_guard.demo.retrieve", return_value=fabricated):
            membership = context_demo_report()
            knowledge = knowledge_demo_report()
            self.assertFalse(membership["demonstrated"])
            self.assertFalse(knowledge["demonstrated"])
            for mode in membership["context_replay"].values():
                self.assertEqual(mode["citations_in_context"], 0)
            for mode in knowledge["knowledge_replay"].values():
                self.assertEqual(mode["membership_passed"], 0)

    def test_card_serialization_and_response_are_separate_shapes(self):
        rows = load_demo_corpus()
        q = {"fact": "refund_days", "effective_on": "2026-02-10", "known_on": "2026-02-10"}
        clean = retrieve_cards(rows, q, point_in_time=True)
        visible = context_ids(clean)
        response = retrieve(rows, q, point_in_time=True)
        self.assertEqual(visible, response["source_ids"])
        response["source_ids"].append("fabricated-id")
        self.assertNotIn("fabricated-id", context_ids(clean))
        leaked = knowledge_cards(rows, q, contaminated=True)
        self.assertGreater(len(leaked), len(clean))
        self.assertEqual(context_ids(clean), visible)
        self.assertNotIn("fabricated-id", context_ids(leaked))
