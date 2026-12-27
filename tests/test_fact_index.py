"""Protect decision semantics and avoid scans of unrelated facts."""
from datetime import date
from dataclasses import FrozenInstanceError
import random
import unittest
from unittest.mock import patch

from asof_guard import Corpus, Decision, Query, Record, grade

D = date(2024, 1, 1)


def brute_force(corpus, query):
    eligible = [r for r in corpus.records if r.eligible(query)]
    if not eligible:
        return Decision("abstain", "NO_ELIGIBLE_SOURCE", ())
    if len(eligible) > 1:
        return Decision("abstain", "AMBIGUOUS_SOURCE", tuple(r.source_id for r in eligible))
    return Decision("answer", "ELIGIBLE_SOURCE", (eligible[0].source_id,), eligible[0].value)


class FactIndexTests(unittest.TestCase):
    def test_matches_full_scan_on_overlaps_and_boundaries(self):
        rng = random.Random(42)
        rows = []
        for i in range(240):
            effective_start, known_start = [rng.randrange(1, 20) for _ in range(2)]
            effective_end = rng.randrange(effective_start + 1, 29)
            known_end = rng.randrange(known_start + 1, 29)
            rows.append(Record(f"source-{i:04}", f"fact-{i % 40:02}", i,
                               date(2024, 1, effective_start),
                               date(2024, 1, effective_end) if i % 3 else None,
                               date(2024, 2, known_start),
                               date(2024, 2, known_end) if i % 4 else None))
        rng.shuffle(rows)
        corpus = Corpus(rows)
        for case in corpus.cases(limit=20000):
            query = Query.from_dict(case["query"])
            self.assertEqual(case["expected"], brute_force(corpus, query).as_dict())
        self.assertEqual(corpus.decide(Query("unknown", D, D)),
                         Decision("abstain", "NO_ELIGIBLE_SOURCE", ()))
        self.assertEqual(corpus.cases(limit=20000),
                         Corpus(reversed(rows)).cases(limit=20000))

    def test_decisions_scan_only_requested_fact(self):
        rows = [Record(f"source-{i}", f"fact-{i}", i, D, None, D, None) for i in range(300)]
        rows.append(Record("other-version", "fact-1", 1, date(2025, 1, 1),
                           None, D, None))
        corpus = Corpus(rows)
        domain_calls = []
        original = Record.eligible
        def count(record, query):
            domain_calls.append(record.fact)
            return original(record, query)
        with patch.object(Record, "eligible", count):
            query = Query("fact-1", D, D)
            self.assertEqual(corpus.decide(query).source_ids, ("source-1",))
            self.assertTrue(grade(corpus, query, {"status": "answer", "value": 1,
                                                "source_ids": ["source-1"]})["passed"])
            self.assertEqual(corpus.decide(Query("absent", D, D)).reason, "NO_ELIGIBLE_SOURCE")
        self.assertEqual(domain_calls, ["fact-1"] * 4)

    def test_matrix_work_is_proportional_to_candidates_not_unrelated_facts(self):
        rows = [Record(f"source-{i}", f"fact-{i}", i, D, None, D, None) for i in range(1000)]
        corpus = Corpus(rows)
        count = 0
        original = Record.eligible
        def counted(record, query):
            nonlocal count
            count += 1
            return original(record, query)
        with patch.object(Record, "eligible", counted):
            cases = corpus.cases()
        self.assertEqual(len(cases), 4000)
        self.assertEqual(count, 4000)

    def test_index_is_readonly_and_preserves_ambiguity_order(self):
        a = Record("a", "price", 10, D, None, D, None)
        b = Record("b", "price", 10, D, None, D, None)
        corpus = Corpus([b, a])
        self.assertEqual(corpus.decide(Query("price", D, D)).source_ids, ("a", "b"))
        self.assertIsInstance(corpus._by_fact["price"], tuple)
        with self.assertRaises(TypeError):
            corpus._by_fact["price"] = ()
        with self.assertRaises(FrozenInstanceError):
            corpus._by_fact = {}

    def test_scale_demo_bounded_and_reproducible(self):
        from examples.scale_demo import run
        first = run(4, 1)
        second = run(4, 1)
        self.assertEqual(first["cases"], 16)
        self.assertEqual(first["matrix_sha256"], second["matrix_sha256"])
        self.assertEqual(first["corpus_sha256"], second["corpus_sha256"])
        for facts, repeats in [(0, 1), (2501, 1), (1, 0), (1, 11), (True, 1)]:
            with self.subTest(facts=facts, repeats=repeats), self.assertRaises(ValueError):
                run(facts, repeats)
