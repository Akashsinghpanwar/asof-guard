"""Self-contained development starter for strict historical evidence CI."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from asof_guard import Corpus, capture_context_suite


def call_application(records, query, *, contaminated=False):
    """Toy independent application; replace with an actual read-only call."""
    day, cutoff = query["effective_on"], query["known_on"]
    eligible = [
        row for row in records
        if row["fact"] == query["fact"]
        and row["effective_from"] <= day
        and (not row.get("effective_to") or day < row["effective_to"])
        and row["known_from"] <= cutoff
        and (not row.get("known_to") or cutoff < row["known_to"])
    ]
    row = eligible[0] if len(eligible) == 1 else None
    cards = [] if row is None else [{"source_id": row["source_id"], "value": row["value"]}]
    # Controlled leak: append future evidence without changing the scripted answer.
    if contaminated:
        cards.extend({"source_id": r["source_id"], "value": r["value"]}
                     for r in records if r["fact"] == query["fact"] and r["known_from"] > cutoff)
    # Capture actual IDs after the serialization boundary, not from the response.
    payload = json.dumps(cards)
    ids = [card["source_id"] for card in json.loads(payload)]
    response = ({"status": "abstain", "source_ids": []} if row is None else
                {"status": "answer", "value": row["value"], "source_ids": [row["source_id"]]})
    return {"response": response, "context_source_ids": ids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for both captures")
    parser.add_argument("--contaminated", action="store_true",
                        help="deliberately append not-yet-known evidence; fixed answers")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory must not already exist")
    records = json.loads(Path(__file__).with_name("corpus.json").read_text(encoding="utf-8"))
    observations, contexts = capture_context_suite(
        Corpus.from_json(records),
        lambda q: call_application(records, q, contaminated=args.contaminated),
        capture_id=uuid4().hex,
    )
    args.output.mkdir()
    for filename, artifact in (("observations.json", observations), ("contexts.json", contexts)):
        (args.output / filename).write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
