"""Counterfactual context membership replay; no generated or live model answers."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, grade_context_suite, capture_context_suite
from asof_guard.demo import context_ids, retrieve, retrieve_cards


def replay(rows):
    corpus=Corpus.from_json(rows)
    # Hold the independent scripted correct output fixed across contexts.
    # This intentionally models a correctly guessed citation that was not
    # in the model input, rather than a real model behavior measurement.
    results={}
    for mode, corrected in [("eligible_context",True),("latest_context",False)]:
        def respond(query):
            # In an application, capture IDs at the actual input boundary
            # before the candidate responds. Here we deliberately hold the
            # scripted answer fixed for a counterfactual test.
            cards=retrieve_cards(rows,query,point_in_time=corrected)
            return {"response":retrieve(rows,query,point_in_time=True),
                    "context_source_ids":context_ids(cards)}
        observations,context=capture_context_suite(corpus,respond)
        report=grade_context_suite(corpus,observations,context)
        results[mode]={"all_passed":report["all_passed"],**report["summary"]}
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus",type=Path,default=Path(__file__).with_name("corpus.json"))
    args=p.parse_args()
    print(json.dumps(replay(json.loads(args.corpus.read_text(encoding="utf-8"))),indent=2))


if __name__=="__main__":
    main()
