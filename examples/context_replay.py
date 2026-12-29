"""Counterfactual context membership replay; no generated or live model answers."""
import argparse
import json
from pathlib import Path

from asof_guard import Corpus, grade_context_suite
from examples.retrieval_demo import capture, retrieve


def replay(rows):
    corpus=Corpus.from_json(rows)
    # Hold the independent scripted correct output fixed across contexts.
    # This intentionally models a correctly guessed citation that was not
    # in the model input, rather than a real model behavior measurement.
    observations=capture(rows,point_in_time=True)
    results={}
    for mode, corrected in [("eligible_context",True),("latest_context",False)]:
        context={"corpus_sha256":corpus.sha256,"contexts":[
            {"case_id":q["case_id"],"source_ids":retrieve(rows,q["query"],
                                                              point_in_time=corrected)["source_ids"]}
            for q in corpus.query_cases()]}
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
