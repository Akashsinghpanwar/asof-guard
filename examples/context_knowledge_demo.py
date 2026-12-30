"""Offline leakage counterfactual: correct citations but extra future evidence."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, Query, capture_context_suite, grade_context_suite
from examples.retrieval_demo import retrieve


def replay(rows):
    corpus = Corpus.from_json(rows)

    def respond(raw_query):
        query = Query.from_dict(raw_query)
        answer = retrieve(rows, raw_query, point_in_time=True)
        # Simulate a retriever that includes extra not-yet-known fact versions
        # alongside the correct cited evidence. Hold the answer fixed.
        extras = [r.source_id for r in corpus.records
                  if r.fact == query.fact and r.known_from > query.known_on]
        return {"response": answer, "context_source_ids": answer["source_ids"] + extras}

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
