"""Demonstrate knowledge-cutoff starvation after lexical top-k retrieval."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from asof_guard import Corpus, capture_suite
from .sqlite_demo import load_snapshot


HERE = Path(__file__).resolve().parent
BASE = """
SELECT f.source_id, f.value_json, f.known_from, f.known_to
FROM facts_fts JOIN facts AS f ON facts_fts.rowid = f.rowid
WHERE facts_fts MATCH :match
  AND f.fact = :fact
  AND f.effective_from <= :effective_on
  AND (f.effective_to IS NULL OR :effective_on < f.effective_to)
"""
KNOWLEDGE = """
  AND f.known_from <= :known_on
  AND (f.known_to IS NULL OR :known_on < f.known_to)
"""
RANK = " ORDER BY bm25(facts_fts), f.known_from DESC, f.source_id DESC"


def initialize(connection, rows):
    load_snapshot(connection, rows)
    # The lexical text is a deliberately controlled fact label; values and
    # revision metadata live in the relational table, not in the FTS index.
    # This makes scores tie for all revisions of the same fact.
    with connection:
        connection.execute("CREATE VIRTUAL TABLE facts_fts USING fts5(label)")
        connection.execute("INSERT INTO facts_fts(rowid, label) SELECT rowid, replace(fact, '_', ' ') FROM facts")


def retrieve(connection, query, *, prefilter):
    # Restrict this fixture to a known fact scope. The MATCH value is bound and
    # quoted as an FTS phrase rather than treated as an arbitrary expression.
    match = '"' + query["fact"].replace("_", " ").replace('"', '""') + '"'
    parameters = {**query, "match": match}
    if prefilter:
        # Detect ambiguity before accepting a result. A rank is not proof that
        # the underlying timeline has only one eligible revision.
        found = connection.execute(BASE + KNOWLEDGE + RANK + " LIMIT 2", parameters).fetchall()
    else:
        # The top result can be a later edition with an identical lexical
        # score. Dropping it now cannot recover an older result excluded by k.
        found = connection.execute(BASE + RANK + " LIMIT 1", parameters).fetchall()
        found = [row for row in found if row[2] <= query["known_on"]
                 and (row[3] is None or query["known_on"] < row[3])]
    if len(found) != 1:
        return {"status": "abstain", "source_ids": []}
    source_id, value_json, _, _ = found[0]
    return {"status": "answer", "value": json.loads(value_json), "source_ids": [source_id]}


def capture(rows, *, prefilter):
    corpus = Corpus.from_json(rows)
    with closing(sqlite3.connect(":memory:")) as connection:
        initialize(connection, rows)
        return capture_suite(corpus, lambda q: retrieve(connection, q, prefilter=prefilter))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=HERE / "corpus.json")
    parser.add_argument("--mode", choices=("postfilter", "prefilter"), required=True)
    args = parser.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    print(json.dumps(capture(rows, prefilter=args.mode == "prefilter"), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
