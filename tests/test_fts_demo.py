"""Actual FTS ranking demonstrates why cutoff tests need recall checks."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from asof_guard import Corpus, grade_suite
from examples.fts_demo import capture, initialize, retrieve

HERE = Path(__file__).resolve().parents[1]


def has_fts5():
    try:
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE VIRTUAL TABLE smoke USING fts5(label)")
        return True
    except sqlite3.OperationalError:
        return False


@unittest.skipUnless(has_fts5(), "SQLite FTS5 is unavailable")
class FTSDemoTests(unittest.TestCase):
    def test_full_fixtures_and_false_abstentions(self):
        for path,count,post_pass in [("examples/corpus.json",36,20),
                                     ("examples/pep719/corpus.json",132,84)]:
            rows=json.loads((HERE/path).read_text())
            corpus=Corpus.from_json(rows)
            with patch.object(Corpus,"decide",side_effect=AssertionError("retrieval read gold")):
                post=capture(rows,prefilter=False)
                pre=capture(rows,prefilter=True)
            post_report=grade_suite(corpus,post,require_complete=True)
            pre_report=grade_suite(corpus,pre,require_complete=True)
            self.assertTrue(post_report["coverage"]["complete"])
            self.assertTrue(pre_report["coverage"]["complete"])
            self.assertEqual(post_report["summary"]["passed"],post_pass)
            self.assertEqual(pre_report["summary"]["passed"],count)
            failures=[(obs,res) for obs,res in zip(post["observations"],post_report["results"])
                      if not res["passed"]]
            self.assertEqual(len(failures),count-post_pass)
            self.assertTrue(all(res["expected"]["status"]=="answer" and
                                obs["response"]=={"status":"abstain","source_ids":[]}
                                for obs,res in failures))

    def test_known_cutoff_filter_before_limit_recovers_older_revision(self):
        rows=json.loads((HERE/"examples/corpus.json").read_text())
        query={"fact":"refund_days","effective_on":"2026-02-10","known_on":"2026-02-10"}
        with closing(sqlite3.connect(":memory:")) as connection:
            initialize(connection,rows)
            self.assertEqual(retrieve(connection,query,prefilter=False),
                             {"status":"abstain","source_ids":[]})
            self.assertEqual(retrieve(connection,query,prefilter=True),
                             {"status":"answer","value":30,"source_ids":["refund-v1"]})

    def test_prefilter_refuses_ambiguous_eligible_rows(self):
        records=[{"source_id":"a","fact":"refund_days","value":30,
                  "effective_from":"2026-01-01","known_from":"2026-01-01"},
                 {"source_id":"b","fact":"refund_days","value":30,
                  "effective_from":"2026-01-01","known_from":"2026-01-02"}]
        with closing(sqlite3.connect(":memory:")) as connection:
            initialize(connection,records)
            query={"fact":"refund_days","effective_on":"2026-01-03","known_on":"2026-01-03"}
            self.assertEqual(retrieve(connection,query,prefilter=True),
                             {"status":"abstain","source_ids":[]})
            self.assertEqual(retrieve(connection,query,prefilter=False)["status"],"answer")
