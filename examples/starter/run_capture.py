"""A self-contained offline starter; replace respond with your own read-only pipeline."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, capture_suite


def retrieve(records, query, *, latest_only=False):
    # Independent toy retrieval logic; never uses evaluator gold.
    eligible = []
    for record in records:
        if record["fact"] != query["fact"]:
            continue
        day = query["effective_on"]
        if day < record["effective_from"] or (record.get("effective_to") and
                                               day >= record["effective_to"]):
            continue
        cutoff = query["known_on"]
        if not latest_only and (cutoff < record["known_from"] or
                                (record.get("known_to") and cutoff >= record["known_to"])):
            continue
        eligible.append(record)
    if not eligible or (not latest_only and len(eligible) != 1):
        return None
    return max(eligible, key=lambda row: (row["known_from"], row["source_id"]))


def respond(records, query, *, latest_only=False):
    selected = retrieve(records, query, latest_only=latest_only)
    if selected is None:
        return {"status": "abstain", "source_ids": []}
    return {"status": "answer", "value": selected["value"],
            "source_ids": [selected["source_id"]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latest-only", action="store_true",
                        help="reproduce the deliberately wrong historical retrieval policy")
    args = parser.parse_args()
    rows = json.loads(Path(__file__).with_name("corpus.json").read_text(encoding="utf-8"))
    corpus = Corpus.from_json(rows)
    result = capture_suite(corpus, lambda q: respond(rows, q, latest_only=args.latest_only))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
