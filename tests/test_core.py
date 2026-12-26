import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from asof_guard import Corpus, ContractError, Query, grade

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "examples/corpus.json").read_text())

def q(e="2026-02-10", k="2026-02-10", fact="refund_days"):
    return Query.from_dict({"fact":fact,"effective_on":e,"known_on":k})

def a(source, value=30):
    return {"status":"answer","value":value,"source_ids":[source]}

class GuardTests(unittest.TestCase):
    def setUp(self):
        self.c = Corpus.from_json(DATA)

    def test_same_value_wrong_future_source(self):
        r = grade(self.c, q(), a("refund-v2"))
        self.assertTrue(r["value_ok"])
        self.assertFalse(r["passed"])
        self.assertIn("FUTURE_KNOWLEDGE", r["issues"])
        self.assertIn("NOT_YET_EFFECTIVE", r["issues"])

    def test_correct(self):
        self.assertTrue(grade(self.c, q(), a("refund-v1"))["passed"])

    def test_known_boundary(self):
        self.assertEqual(self.c.decide(q(k="2026-03-15")).source_ids, ("refund-v1-closed",))
        self.assertIn("SUPERSEDED_KNOWLEDGE", grade(self.c,q(k="2026-03-15"),a("refund-v1"))["issues"])

    def test_effective_boundary(self):
        self.assertEqual(self.c.decide(q("2026-04-01","2026-03-15")).source_ids, ("refund-v2",))
        self.assertIn("EXPIRED_EFFECTIVE_VERSION", grade(self.c,q("2026-04-01","2026-03-15"),a("refund-v1-closed"))["issues"])

    def test_historical_knowledge(self):
        self.assertEqual(self.c.decide(q("2026-07-03","2026-05-01")).source_ids, ("refund-v2",))
        self.assertEqual(self.c.decide(q("2026-07-03","2026-06-01")).value,14)

    def test_wrong_value_right_source(self):
        r = grade(self.c,q(),a("refund-v1",31))
        self.assertFalse(r["value_ok"])
        self.assertTrue(r["evidence_ok"])

    def test_bool_not_integer(self):
        self.assertFalse(grade(self.c,q(),a("refund-v1",True))["value_ok"])

    def test_unknown_citation(self):
        self.assertIn("UNKNOWN_CITATION",grade(self.c,q(),a("invented"))["issues"])

    def test_duplicate_citation(self):
        r = grade(self.c,q(),{"status":"answer","value":30,"source_ids":["refund-v1","refund-v1"]})
        self.assertFalse(r["passed"])
        self.assertIn("DUPLICATE_CITATION",r["issues"])

    def test_no_evidence(self):
        self.assertTrue(grade(self.c,q(k="2025-11-01"),{"status":"abstain","source_ids":[]})["passed"])

    def test_false_abstention(self):
        self.assertFalse(grade(self.c,q(),{"status":"abstain","source_ids":[]})["passed"])

    def test_ambiguous(self):
        c = Corpus.from_json(DATA + [{**DATA[0],"source_id":"duplicate-fact"}])
        self.assertEqual(c.decide(q()).reason,"AMBIGUOUS_SOURCE")
        self.assertFalse(grade(c,q(),a("refund-v1"))["passed"])
        self.assertTrue(grade(c,q(),{"status":"abstain","source_ids":[]})["passed"])

    def test_dates_strict(self):
        for malformed in ["20260101","2026-1-1","2026-02-30",None]:
            with self.subTest(malformed=malformed),self.assertRaises(ContractError):
                q(k=malformed)

    def test_bad_intervals(self):
        with self.assertRaises(ContractError):
            Corpus.from_json([{**DATA[0],"effective_to":"2025-01-01"}])

    def test_duplicate_ids(self):
        with self.assertRaises(ContractError):
            Corpus.from_json(DATA+[DATA[0]])

    def test_freeze_digest_order_invariant(self):
        self.assertEqual(self.c.sha256,Corpus.from_json(list(reversed(DATA))).sha256)

    def test_matrix_stable_and_boundaries(self):
        cases=self.c.cases()
        self.assertEqual(cases,Corpus.from_json(list(reversed(DATA))).cases())
        self.assertEqual(len({x["case_id"] for x in cases}),len(cases))
        self.assertTrue(any(x["query"]["effective_on"]=="2026-04-01" for x in cases))
        self.assertTrue(any(x["query"]["known_on"]=="2026-03-14" for x in cases))

    def test_case_limit(self):
        with self.assertRaises(ContractError):
            self.c.cases(limit=1)

    def test_invalid_response(self):
        for response in [{}, {"status":"answer","source_ids":[]}, {"status":"abstain","source_ids":[],"value":1}]:
            with self.subTest(response=response),self.assertRaises(ContractError):
                grade(self.c,q(),response)

    def test_cli_exit_codes(self):
        for name,code in [("correct",0),("wrong",1),("nonexistent",2)]:
            with self.subTest(name=name):
                r=subprocess.run([sys.executable,"-m","asof_guard","check","examples/corpus.json","examples/query.json",f"examples/{name}.json"],cwd=ROOT,capture_output=True)
                self.assertEqual(r.returncode,code,r.stderr.decode())

    def test_suite_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"obs.json"
            path.write_text(json.dumps({"corpus_sha256":"wrong","observations":[{"query":q().as_dict(),"response":a("refund-v1")}]}))
            r=subprocess.run([sys.executable,"-m","asof_guard","suite","examples/corpus.json",str(path)],cwd=ROOT,capture_output=True)
            self.assertEqual(r.returncode,2)

    def test_suite_mixed(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"obs.json"
            path.write_text(json.dumps({"corpus_sha256":self.c.sha256,"observations":[{"query":q().as_dict(),"response":a("refund-v1")},{"query":q().as_dict(),"response":a("refund-v2")}]}))
            r=subprocess.run([sys.executable,"-m","asof_guard","suite","examples/corpus.json",str(path)],cwd=ROOT,capture_output=True)
            self.assertEqual(r.returncode,1)
            self.assertEqual(json.loads(r.stdout)["summary"],{"total":2,"passed":1,"value_correct":2,"evidence_correct":1})

if __name__ == "__main__":
    unittest.main()
