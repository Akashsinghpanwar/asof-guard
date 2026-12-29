import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from asof_guard import Corpus, ContractError, Query, grade, grade_suite, import_snapshots
from examples.pep719.replay import capture

ROOT = Path(__file__).resolve().parents[1]


def snapshot(d, *rows):
    return {"known_on": d, "records": list(rows)}


def row(sid, value=30):
    return {"source_id": sid, "fact": "refund_days", "value": value,
            "effective_from": "2026-01-01"}


class SnapshotTests(unittest.TestCase):
    def test_same_value_new_source_and_retirement(self):
        old, correction = row("old"), row("correction")
        s = [snapshot("2026-01-05", old), snapshot("2026-02-01", old),
             snapshot("2026-03-15", correction), snapshot("2026-04-01")]
        corpus = import_snapshots(s)
        self.assertEqual(corpus.by_id["old"].as_dict()["known_from"], "2026-01-05")
        self.assertEqual(corpus.by_id["old"].as_dict()["known_to"], "2026-03-15")
        self.assertEqual(corpus.by_id["correction"].as_dict()["known_to"], "2026-04-01")
        for date, expected in [("2026-01-04", ()), ("2026-01-05", ("old",)),
                               ("2026-03-14", ("old",)), ("2026-03-15", ("correction",)),
                               ("2026-04-01", ())]:
            q = Query.from_dict({"fact":"refund_days", "effective_on":"2026-01-10", "known_on":date})
            self.assertEqual(corpus.decide(q).source_ids, expected)
        q = Query.from_dict({"fact":"refund_days","effective_on":"2026-01-10","known_on":"2026-02-10"})
        result = grade(corpus, q, {"status":"answer","value":30,"source_ids":["correction"]})
        self.assertTrue(result["value_ok"])
        self.assertFalse(result["evidence_ok"])
        self.assertEqual(import_snapshots(s[:3]).by_id["correction"].known_to, None)

    def test_independent_records_and_normalization(self):
        a = row("a")
        b = dict(row("b", 7), fact="delivery_days", effective_to="2026-05-01")
        s = [snapshot("2026-01-01"), snapshot("2026-01-02", a, b),
             snapshot("2026-01-03", dict(a, effective_to=None)),
             snapshot("2026-01-04", a)]
        corpus = import_snapshots(s)
        self.assertIsNone(corpus.by_id["a"].known_to)
        self.assertEqual(corpus.by_id["b"].as_dict()["known_to"],"2026-01-03")
        self.assertEqual(import_snapshots([s[0],snapshot("2026-01-02",b,a),*s[2:]]).sha256, corpus.sha256)

    def test_fail_closed_incomplete_or_reused_identity(self):
        a=row("a", 1)
        invalid = [[], [snapshot("2026-01-01")],
                   [snapshot("2026-01-01",a),snapshot("2026-01-01",a)],
                   [snapshot("2026-01-02",a),snapshot("2026-01-01",a)],
                   [snapshot("2026-01-01",a,a)],
                   [snapshot("2026-01-01",a),snapshot("2026-01-02",row("a",True))],
                   [snapshot("2026-01-01",a),snapshot("2026-01-02",row("a",1.0))],
                   [snapshot("2026-01-01",a),snapshot("2026-01-02",dict(a,effective_to="2026-03-01"))],
                   [snapshot("2026-01-01",a),snapshot("2026-01-02"),snapshot("2026-01-03",a)],
                   [snapshot("2026-01-01",dict(a,known_from="2025-12-01"))],
                   [snapshot("2026-01-01T00:00:00Z",a)],
                   [{"known_on":"2026-01-01","records":[],"partial":True}],
                   [{"known_on":"2026-01-01","records":{}}],
                   [snapshot("2026-01-01",dict(a,effective_to="2025-01-01"))]]
        for data in invalid:
            with self.subTest(data=data), self.assertRaises(ContractError):
                import_snapshots(data)

    def test_archive_round_trip_and_replay(self):
        raw=json.loads((ROOT/"examples/pep719/corpus.json").read_text())
        dates=sorted({d for r in raw for d in (r["known_from"],r["known_to"]) if d is not None})
        # Last empty snapshot closes the deliberately bounded fixture scope.
        snapshots=[snapshot(d,*[{k:v for k,v in r.items() if k not in {"known_from","known_to"}}
                                for r in raw if r["known_from"]<=d
                                and (r["known_to"] is None or d<r["known_to"])])
                   for d in dates]
        actual=import_snapshots(snapshots)
        expected=Corpus.from_json(raw)
        self.assertEqual(actual.sha256,expected.sha256)
        self.assertEqual(actual.query_cases(),expected.query_cases())
        self.assertEqual(grade_suite(actual,capture(True),require_complete=True)["summary"]["passed"],132)
        self.assertEqual(grade_suite(actual,capture(False),require_complete=True)["summary"]["passed"],72)

    def test_cli_round_trip_no_partial_output(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"snapshots.json"
            raw=[snapshot("2026-01-01",row("old")),snapshot("2026-02-01",row("new"))]
            path.write_text(json.dumps(raw))
            cmd=[sys.executable,"-m","asof_guard","import-snapshots",str(path)]
            result=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(Corpus.from_json(json.loads(result.stdout)).sha256,import_snapshots(raw).sha256)
            path.write_text(json.dumps(raw+[raw[0]]))
            result=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertEqual(result.stdout,b"")
            path.write_text('[{"known_on":"2026-01-01","known_on":"2026-01-02","records":[]}]')
            result=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertEqual(result.stdout,b"")
