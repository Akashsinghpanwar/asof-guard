"""Offline toy retrieval pipeline for versioned policy facts.

The retriever sees only query fields and raw synthetic records, not the fixture
oracle. No LLM is called; this demonstrates a retrieval/citation bug, not a
model performance benchmark.
"""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus


def retrieve(rows, query, *, point_in_time):
    """Simulate effective-time lookup with/without knowledge-time filtering."""
    candidates = []
    for row in rows:
        if row["fact"] != query["fact"]:
            continue
        effective = query["effective_on"]
        if effective < row["effective_from"] or (row.get("effective_to") and effective >= row["effective_to"]):
            continue
        if point_in_time:
            known = query["known_on"]
            if known < row["known_from"] or (row.get("known_to") and known >= row["known_to"]):
                continue
        candidates.append(row)
    if not candidates or (point_in_time and len(candidates) != 1):
        return {"status": "abstain", "source_ids": []}
    # A common bug: use the most recently published candidate even when
    # the question asks about an earlier knowledge cutoff.
    selected = max(candidates, key=lambda r: (r["known_from"], r["effective_from"], r["source_id"]))
    return {"status": "answer", "value": selected["value"], "source_ids": [selected["source_id"]]}


def capture(rows, *, point_in_time):
    corpus = Corpus.from_json(rows)
    observations = []
    for case in corpus.cases():
        # The demo passes only the query (never case["expected"]) to retrieval.
        q = case["query"]
        response = retrieve(rows, q, point_in_time=point_in_time)
        observations.append({"query": q, "case_id": case["case_id"], "response": response})
    return {"corpus_sha256": corpus.sha256, "observations": observations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("effective-only", "as-of"), required=True)
    args = parser.parse_args()
    rows = json.loads(Path(__file__).with_name("corpus.json").read_text(encoding="utf-8"))
    print(json.dumps(capture(rows, point_in_time=args.mode == "as-of"), indent=2))


if __name__ == "__main__":
    main()
