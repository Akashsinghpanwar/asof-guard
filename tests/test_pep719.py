import hashlib
import json
from pathlib import Path
import unittest

from asof_guard import Corpus, Query, grade
from examples.pep719.verify_sources import verify_snapshot

ROOT = Path(__file__).resolve().parents[1] / "examples" / "pep719"


class PublicFixtureTests(unittest.TestCase):
    def setUp(self):
        self.snapshots = json.loads((ROOT / "snapshots.json").read_text())
        self.raw = json.loads((ROOT / "corpus.json").read_text())
        self.corpus = Corpus.from_json(self.raw)

    def query(self, fact, known, effective="2024-09-15"):
        return Query.from_dict({"fact": fact, "known_on": known, "effective_on": effective})

    def test_manifest_matches_snapshot_facts(self):
        self.assertEqual(len(self.snapshots), 5)
        self.assertEqual(len(self.raw), 15)
        for i,s in enumerate(self.snapshots):
            for fact,value in s["facts"].items():
                r=self.corpus.by_id[f"pep719/{s['commit_sha']}/{fact}"]
                self.assertEqual(r.value,value)
                self.assertEqual(r.known_from.isoformat(),s["committer_utc"][:10])
                end=self.snapshots[i+1]["committer_utc"][:10] if i+1<len(self.snapshots) else "2024-10-10"
                self.assertEqual(r.known_to.isoformat(),end)

    def test_same_value_wrong_vintage(self):
        q=Query.from_dict(json.loads((ROOT/"query.json").read_text()))
        wrong=grade(self.corpus,q,json.loads((ROOT/"wrong.json").read_text()))
        correct=grade(self.corpus,q,json.loads((ROOT/"correct.json").read_text()))
        self.assertTrue(correct["passed"])
        self.assertTrue(wrong["value_ok"])
        self.assertFalse(wrong["evidence_ok"])
        self.assertIn("FUTURE_KNOWLEDGE",wrong["issues"])

    def test_changed_schedule_and_status(self):
        for date,value,status in [
            ("2024-09-27","2024-10-01","expected"),
            ("2024-09-28","2024-10-07","expected"),
            ("2024-10-08","2024-10-07","expected"),
            ("2024-10-09","2024-10-07","actual"),
        ]:
            self.assertEqual(self.corpus.decide(self.query("final_date",date)).value,value)
            self.assertEqual(self.corpus.decide(self.query("final_status",date)).value,status)

    def test_endpoints_and_scope(self):
        for q in [self.query("beta1_date","2024-07-31"),self.query("beta1_date","2024-10-10"),
                  self.query("beta1_date","2024-09-15","2024-10-08")]:
            self.assertEqual(self.corpus.decide(q).status,"abstain")
        self.assertEqual(len(self.corpus.cases()),132)

    def test_all_generated_cases_match_independent_snapshot_selection(self):
        for case in self.corpus.cases():
            q=case["query"]
            eligible=[s for s in self.snapshots if s["committer_utc"][:10] <= q["known_on"]]
            expected=case["expected"]
            if not eligible or q["known_on"] >= "2024-10-10" or not ("2023-05-22" <= q["effective_on"] < "2024-10-08"):
                self.assertEqual(expected["status"],"abstain",q)
            else:
                snapshot=eligible[-1]
                self.assertEqual(expected["value"],snapshot["facts"][q["fact"]],q)
                self.assertEqual(expected["source_ids"],[f"pep719/{snapshot['commit_sha']}/{q['fact']}"],q)

    def test_verifier_checks_hash_and_status_not_just_date(self):
        data=b"Actual:\n- 3.13.0 beta 1: Wednesday, 2024-05-08\nExpected:\n- 3.13.0 final: Tuesday, 2024-10-01\nThis document is placed in the public domain or under the CC0-1.0-Universal\n"
        snapshot={"sha256":hashlib.sha256(data).hexdigest(),
                  "facts":{"beta1_date":"2024-05-08","final_date":"2024-10-01","final_status":"expected"}}
        self.assertEqual(verify_snapshot(snapshot,data),snapshot["facts"])
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            verify_snapshot(snapshot,data+b" ")
        with self.assertRaisesRegex(ValueError,"milestone values differ"):
            verify_snapshot({**snapshot,"facts":{**snapshot["facts"],"final_status":"actual"}},data)
