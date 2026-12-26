"""Replay a synthetic version activation, failed index, and rollback ledger."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, capture_suite

HERE = Path(__file__).resolve().parent


def retrieve(events, query, *, as_of):
    # The app reads its activation log, not expected eligibility intervals.
    if query["fact"] != "return_days" or query["effective_on"] < "2026-01-01":
        return {"status": "abstain", "source_ids": []}
    active = None
    for event in events:
        if as_of and event["on"] > query["known_on"]:
            break
        if event["event"] == "activated":
            active = event
    if active is None:
        return {"status": "abstain", "source_ids": []}
    return {"status": "answer", "value": active["value"],
            "source_ids": [f"{active['revision']}@{active['activation_id']}"]}


def capture(as_of):
    events = json.loads((HERE / "events.json").read_text(encoding="utf-8"))
    corpus = Corpus.from_json(json.loads((HERE / "corpus.json").read_text(encoding="utf-8")))
    return capture_suite(corpus, lambda query: retrieve(events, query, as_of=as_of))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("current", "as-of"), required=True)
    args = parser.parse_args()
    print(json.dumps(capture(args.mode == "as-of"), indent=2))


if __name__ == "__main__":
    main()
