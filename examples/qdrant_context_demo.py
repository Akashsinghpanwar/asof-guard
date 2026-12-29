"""Check serialized context from actual Qdrant local queries, with fixed scripted answers."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, capture_context_suite, grade_context_suite
from asof_guard.demo import retrieve as scripted_response
from examples.qdrant_demo import build_store, query_hits

MODES = ("effective-only", "as-of", "drop-ids")


def model_input(hits, *, drop_ids):
    """Serialize visible evidence cards, not the candidate's citation claims."""
    cards = []
    for hit in hits:
        card = {"value": hit.payload["value"]}
        if not drop_ids:
            card["source_id"] = hit.payload["source_id"]
        cards.append(card)
    return json.dumps(cards, ensure_ascii=False, allow_nan=False)


def capture(rows, *, mode):
    if mode not in MODES:
        raise ValueError("unknown context replay mode")
    corpus = Corpus.from_json(rows)
    client = build_store(rows)
    try:
        def respond(query):
            hits = query_hits(client, query, point_in_time=mode != "effective-only")
            visible = model_input(hits, drop_ids=mode == "drop-ids")
            # Capture from the serialized model-facing payload, not index
            # metadata that might have been removed before the model call.
            ids = list(dict.fromkeys(card["source_id"] for card in json.loads(visible)
                                    if "source_id" in card))
            # No model is called. Fix the independent scripted answer to
            # expose latent context errors even when its citation is right.
            response = scripted_response(rows, query, point_in_time=True)
            return {"response": response, "context_source_ids": ids}

        return capture_context_suite(corpus, respond)
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path,
                        default=Path(__file__).with_name("corpus.json"))
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--capture", action="store_true",
                        help="emit paired observations and contexts instead of graded report")
    args = parser.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    observations, contexts = capture(rows, mode=args.mode)
    if args.capture:
        print(json.dumps({"observations": observations, "contexts": contexts}, indent=2))
        return 0
    report = grade_context_suite(Corpus.from_json(rows), observations, contexts)
    print(json.dumps(report, indent=2))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
