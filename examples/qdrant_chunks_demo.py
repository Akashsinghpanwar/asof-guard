"""Replay chunked retrieval; group by version before deciding ambiguity."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, capture_suite, grade_suite
from examples.qdrant_demo import COLLECTION, build_store, query_filter, query_hits


def retrieve(client, query, *, mode):
    if mode == "grouped":
        # Qdrant performs grouping after both date filters. Limit counts
        # distinct version IDs, not individual chunks.
        groups = client.query_points_groups(
            COLLECTION, query=[1.0], group_by="source_id", group_size=1,
            limit=2, query_filter=query_filter(query, point_in_time=True),
            with_payload=True,
        ).groups
        if len(groups) != 1:
            return {"status": "abstain", "source_ids": []}
        payload = groups[0].hits[0].payload
    elif mode in ("raw-top-two", "dedup-top-two"):
        hits = query_hits(client, query, point_in_time=True)
        if mode == "dedup-top-two":
            # Deliberately flawed: a second eligible version can be hidden
            # by two chunks belonging to the first version.
            hits = list({hit.payload["source_id"]: hit for hit in hits}.values())
        if len(hits) != 1:
            return {"status": "abstain", "source_ids": []}
        payload = hits[0].payload
    else:
        raise ValueError("unknown retrieval mode")
    return {"status": "answer", "value": payload["value"],
            "source_ids": [payload["source_id"]]}


def capture(rows, *, mode):
    corpus = Corpus.from_json(rows)
    client = build_store(rows, chunks_per_version=3)
    try:
        return capture_suite(corpus, lambda q: retrieve(client, q, mode=mode))
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path(__file__).with_name("corpus.json"))
    parser.add_argument("--mode", choices=("raw-top-two", "dedup-top-two", "grouped"), required=True)
    args = parser.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    report = grade_suite(Corpus.from_json(rows), capture(rows, mode=args.mode), require_complete=True)
    print(json.dumps(report, indent=2))
    return 0 if report["coverage"]["complete"] and report["summary"]["passed"] == report["summary"]["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
