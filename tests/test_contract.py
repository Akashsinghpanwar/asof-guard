"""Regression tests for direct API contracts and frozen corpus snapshots."""
from dataclasses import FrozenInstanceError, replace
from datetime import date, datetime
import json
from pathlib import Path
import unittest

from asof_guard import Corpus, ContractError, Query, Record, grade

D = date(2026, 1, 1)
R = Record("v1", "price", 10, D, None, D, None)
Q = Query("price", D, D)


class DirectContractTests(unittest.TestCase):
    def test_record_validation(self):
        for change in [
            {"source_id": ""},
            {"fact": " price"},
            {"value": []},
            {"value": float("nan")},
            {"value": None},
            {"value": "\ud800"},
            {"effective_from": "2026-01-01"},
            {"effective_to": datetime(2026, 2, 1)},
            {"effective_to": D},
            {"known_from": None},
            {"known_to": date(2025, 12, 31)},
        ]:
            with self.subTest(change=change), self.assertRaises(ContractError):
                replace(R, **change)

    def test_query_validation(self):
        for change in [
            {"fact": " "},
            {"fact": "\udfff"},
            {"effective_on": datetime(2026, 1, 1)},
            {"known_on": "2026-01-01"},
            {"known_on": None},
        ]:
            with self.subTest(change=change), self.assertRaises(ContractError):
                replace(Q, **change)

    def test_direct_and_json_identical(self):
        direct = Corpus([R])
        parsed = Corpus.from_json([R.as_dict()])
        self.assertEqual(direct.sha256, parsed.sha256)
        self.assertEqual(direct.decide(Q), parsed.decide(Query.from_dict(Q.as_dict())))
        self.assertEqual(direct.cases(), parsed.cases())

    def test_reject_non_records(self):
        for obj in [None, [R.as_dict()], [object()]]:
            with self.subTest(obj=obj), self.assertRaises(ContractError):
                Corpus(obj)

    def test_reject_non_query_even_empty_corpus(self):
        for corpus in [Corpus([]), Corpus([R])]:
            with self.assertRaises(ContractError):
                corpus.decide(Q.as_dict())

    def test_snapshot_defensive_copy(self):
        rows = [R]
        c = Corpus(rows)
        digest = c.sha256
        rows.clear()
        record_json = c.records[0].as_dict()
        record_json["value"] = 999
        self.assertEqual(c.sha256, digest)
        self.assertEqual(c.decide(Q).value, 10)

    def test_snapshot_readonly(self):
        c = Corpus([R])
        for key, val in [("sha256", "bogus"), ("records", ()), ("by_id", {})]:
            with self.subTest(key=key), self.assertRaises(FrozenInstanceError):
                setattr(c, key, val)
        with self.assertRaises(TypeError):
            c.by_id["v1"] = replace(R, value=999)
        with self.assertRaises(FrozenInstanceError):
            c.records[0].value = 999
        self.assertFalse(hasattr(c, "__dict__"))
        self.assertFalse(hasattr(R, "__dict__"))
        self.assertFalse(hasattr(Q, "__dict__"))
        self.assertTrue(grade(c, Q, {"status": "answer", "value": 10, "source_ids": ["v1"]})["passed"])

    def test_non_string_keys_fail_contract(self):
        with self.assertRaises(ContractError):
            Query.from_dict({1: "price", "extra": 0})

    def test_example_digest_canonicalization_unchanged(self):
        raw = json.loads((Path(__file__).resolve().parents[1] / "examples/corpus.json").read_text())
        c = Corpus.from_json(raw)
        normalized = [{**r, "effective_to": r.get("effective_to"), "known_to": r.get("known_to")} for r in raw]
        import hashlib
        digest = hashlib.sha256(json.dumps(sorted(normalized, key=lambda r: r["source_id"]),
                                           sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(c.sha256, digest)
