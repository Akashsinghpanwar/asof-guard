"""Replay real Qdrant local-mode retrieval with and without knowledge filters."""
import argparse
from datetime import date
import json
from pathlib import Path

from qdrant_client import QdrantClient, models

from asof_guard import Corpus, capture_suite

COLLECTION = "versioned_facts"
OPEN_END = date.max.toordinal() + 1


def day(text):
    return date.fromisoformat(text).toordinal()


def build_store(rows, *, chunks_per_version=1):
    # Validate the independent source snapshot before populating the index.
    Corpus.from_json(rows)
    client = QdrantClient(":memory:")
    client.create_collection(COLLECTION,
                             vectors_config=models.VectorParams(size=1, distance=models.Distance.DOT))
    points = []
    for idx, row in enumerate(rows):
        payload = {"fact": row["fact"], "source_id": row["source_id"], "value": row["value"]}
        for field in ("effective", "known"):
            payload[field + "_from"] = day(row[field + "_from"])
            end = row.get(field + "_to")
            payload[field + "_to"] = day(end) if end else OPEN_END
        # Controlled scores deliberately prefer newer revisions. This is
        # not a learned embedding or realistic semantic similarity benchmark.
        for chunk in range(chunks_per_version):
            points.append(models.PointStruct(id=idx * chunks_per_version + chunk,
                                             vector=[float(payload["known_from"])],
                                             payload={**payload, "chunk_index": chunk}))
    client.upsert(COLLECTION, points=points)
    return client


def interval_conditions(prefix, cutoff):
    return [
        models.FieldCondition(key=prefix + "_from", range=models.Range(lte=cutoff)),
        models.FieldCondition(key=prefix + "_to", range=models.Range(gt=cutoff)),
    ]


def query_filter(query, *, point_in_time):
    conditions = [models.FieldCondition(key="fact", match=models.MatchValue(value=query["fact"]))]
    conditions += interval_conditions("effective", day(query["effective_on"]))
    if point_in_time:
        conditions += interval_conditions("known", day(query["known_on"]))
    return models.Filter(must=conditions)


def query_hits(client, query, *, point_in_time):
    return client.query_points(COLLECTION, query=[1.0],
                               query_filter=query_filter(query, point_in_time=point_in_time),
                               with_payload=True, limit=2 if point_in_time else 1).points


def retrieve(client, query, *, point_in_time):
    hits = query_hits(client, query, point_in_time=point_in_time)
    # Two hits in one fact scope indicate ambiguity, not a reason to guess.
    if not hits or (point_in_time and len(hits) != 1):
        return {"status": "abstain", "source_ids": []}
    payload = hits[0].payload
    return {"status": "answer", "value": payload["value"],
            "source_ids": [payload["source_id"]]}


def capture(rows, *, point_in_time):
    corpus = Corpus.from_json(rows)
    client = build_store(rows)
    try:
        return capture_suite(corpus, lambda q: retrieve(client, q, point_in_time=point_in_time))
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path,
                        default=Path(__file__).with_name("corpus.json"))
    parser.add_argument("--mode", choices=("effective-only", "as-of"), required=True)
    args = parser.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    print(json.dumps(capture(rows, point_in_time=args.mode == "as-of"), indent=2))


if __name__ == "__main__":
    main()
