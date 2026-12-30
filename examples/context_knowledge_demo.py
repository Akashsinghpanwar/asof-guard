"""Offline leakage counterfactual: correct citations but extra future evidence."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, capture_context_suite, grade_context_suite
from asof_guard.demo import context_ids, knowledge_cards, retrieve


def replay(rows):
    corpus = Corpus.from_json(rows)

    def respond(raw_query):
        # Simulate an independent renderer with extra future evidence.
        # Capture the serialized cards, not the answer's emitted citations.
        cards = knowledge_cards(rows, raw_query, contaminated=True)
        return {"response": retrieve(rows, raw_query, point_in_time=True),
                "context_source_ids": context_ids(cards)}

    observations, contexts = capture_context_suite(corpus, respond)
    ordinary = grade_context_suite(corpus, observations, contexts)
    strict = grade_context_suite(corpus, observations, contexts, require_known_context=True)
    return {"ordinary": ordinary["summary"], "strict": strict["summary"],
            "future_context_cases": sum("FUTURE_CONTEXT_KNOWLEDGE" in row["issues"]
                                        for row in strict["results"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path(__file__).with_name("corpus.json"))
    args = parser.parse_args()
    print(json.dumps(replay(json.loads(args.corpus.read_text(encoding="utf-8"))), indent=2))
