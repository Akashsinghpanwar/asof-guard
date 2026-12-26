"""Replay point-in-time evidence regressions against a local SQLite fact store."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from asof_guard import Corpus, capture_suite


HERE = Path(__file__).resolve().parent

SCHEMA = """
CREATE TABLE facts (
    source_id TEXT PRIMARY KEY NOT NULL,
    fact TEXT NOT NULL,
    value_json TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    known_from TEXT NOT NULL,
    known_to TEXT
);
CREATE INDEX facts_lookup ON facts(fact, effective_from, known_from);
"""
EFFECTIVE = """
SELECT source_id, value_json FROM facts
WHERE fact = :fact
  AND effective_from <= :effective_on
  AND (effective_to IS NULL OR :effective_on < effective_to)
"""
KNOWN = """
  AND known_from <= :known_on
  AND (known_to IS NULL OR :known_on < known_to)
"""


def load_snapshot(connection, rows):
    """Populate a fresh example database from normalized, trusted records."""
    # Validate once at ingestion. Keep scalar JSON representations unchanged;
    # SQLite's type affinity could otherwise turn true into 1 or 1.0 into 1.
    records = Corpus.from_json(rows).records
    with connection:
        connection.executescript(SCHEMA)
        connection.executemany(
            """INSERT INTO facts VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [(r.source_id, r.fact, json.dumps(r.value, allow_nan=False),
              r.effective_from.isoformat(),
              r.effective_to.isoformat() if r.effective_to else None,
              r.known_from.isoformat(),
              r.known_to.isoformat() if r.known_to else None)
             for r in records],
        )


def retrieve(connection, query, *, point_in_time):
    """Retrieve actual values and citations; never consult the expected answer."""
    if point_in_time:
        # Two matches are sufficient to detect ambiguity. Never silently choose
        # one matching revision when the timeline itself is inconsistent.
        sql = EFFECTIVE + KNOWN + " LIMIT 2"
    else:
        sql = EFFECTIVE + """
ORDER BY known_from DESC, effective_from DESC, source_id DESC LIMIT 1
"""
    rows = connection.execute(sql, query).fetchall()
    if len(rows) != 1:
        return {"status": "abstain", "source_ids": []}
    source_id, value_json = rows[0]
    return {"status": "answer", "value": json.loads(value_json),
            "source_ids": [source_id]}


def capture(rows, *, point_in_time):
    corpus = Corpus.from_json(rows)
    with closing(sqlite3.connect(":memory:")) as connection:
        load_snapshot(connection, rows)
        return capture_suite(
            corpus, lambda query: retrieve(connection, query, point_in_time=point_in_time)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=HERE / "corpus.json",
                        help="Trusted local JSON snapshot (default: synthetic fixture)")
    parser.add_argument("--mode", choices=("effective-only", "as-of"), required=True)
    args = parser.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    print(json.dumps(capture(rows, point_in_time=args.mode == "as-of"), indent=2))


if __name__ == "__main__":
    main()
