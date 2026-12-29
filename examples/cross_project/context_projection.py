"""Counterfactual: accurate citation, missing projected document identifier."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from asof_guard import Corpus, grade_context_suite
from toolslice import compile_policy, encode
from examples.retrieval_demo import capture
from examples.cross_project.replay import historical_tool


def context_projection(rows, *, value_type, mode, max_bytes=None):
    """Grade fixed correct responses against IDs in actual serialized cards.

    The answer is scripted separately and deliberately held fixed. This is
    not a test of model behavior. The model-visible context is defined as
    the evidence cards; diagnostic metadata is not a versioned source.
    """
    if mode not in ("raw", "preserve", "drop-id"):
        raise ValueError("unknown context projection mode")
    corpus = Corpus.from_json(rows)
    observations = capture(rows, point_in_time=True)
    fields = {"value": {"type": value_type}}
    if mode == "preserve":
        fields["source_id"] = {"type": "string"}
    contract = compile_policy({"type": "object", "fields": {
        "cards": {"type": "array", "items": {"type": "object", "fields": fields}}}})
    contexts = []
    total_bytes = 0
    for case in corpus.query_cases():
        retrieved = historical_tool(rows, case["query"])
        raw = {"cards": [{"source_id": source_id, "value": retrieved["value"]}
                         for source_id in retrieved["source_ids"]],
               "retrieval_trace": retrieved["retrieval_trace"]}
        # Only the exact bytes ready to pass to the answer stage are decoded
        # and inspected. Never populate captured IDs from the raw result,
        # model's claimed citation, or expected oracle.
        payload = encode(raw) if mode == "raw" else contract.payload(raw,max_bytes=max_bytes)
        visible = json.loads(payload)
        ids = sorted({card["source_id"] for card in visible["cards"] if "source_id" in card})
        contexts.append({"case_id":case["case_id"],"source_ids":ids})
        total_bytes += len(payload)

    report = grade_context_suite(corpus, observations,
                                 {"corpus_sha256":corpus.sha256,"contexts":contexts})
    return {"payload_bytes":total_bytes, "all_passed":report["all_passed"],
            "coverage_complete":report["observation_coverage"]["complete"] and report["context_coverage"]["complete"],
            **report["summary"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus",type=Path)
    parser.add_argument("--value-type",choices=("integer","string"),required=True)
    args=parser.parse_args()
    rows=json.loads(args.corpus.read_text(encoding="utf-8"))
    print(json.dumps({m:context_projection(rows,value_type=args.value_type,mode=m)
                      for m in ("raw","preserve","drop-id")},indent=2))


if __name__=="__main__":
    main()
