"""Copyable context gate with a deliberately scripted, offline application."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, capture_context_suite

from run_capture import retrieve, respond


def call_application(records, query, *, mode="eligible"):
    # This simulates the model-input boundary, after retrieval and projection.
    row = retrieve(records, query, latest_only=mode == "latest")
    cards = [] if row is None else [{"source_id": row["source_id"], "value": row["value"]}]
    if mode == "removed-ids":
        cards = [{"value": card["value"]} for card in cards]
    payload = json.dumps(cards)
    visible_ids = [card["source_id"] for card in json.loads(payload)
                   if "source_id" in card]

    # A fixed scripted answer stands in for a model that remembers the right
    # citation, even when that ID was not in its actual input. This deliberate
    # counterfactual is NOT an implementation of a real model.
    response = respond(records, query)
    # In your application replace this function with one real read-only call:
    # independently record the visible IDs and the actual emitted response
    # from that SAME execution. Never infer visible IDs from the answer.
    return {"response": response, "context_source_ids": visible_ids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for both captures")
    parser.add_argument("--mode", choices=("eligible", "latest", "removed-ids"),
                        default="eligible")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory must not already exist")
    records = json.loads(Path(__file__).with_name("corpus.json").read_text(encoding="utf-8"))
    observations, contexts = capture_context_suite(
        Corpus.from_json(records),
        lambda query: call_application(records, query, mode=args.mode),
    )
    # Capture the complete pair before creating any output.
    args.output.mkdir()
    for filename, data in (("observations.json", observations), ("contexts.json", contexts)):
        (args.output / filename).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
