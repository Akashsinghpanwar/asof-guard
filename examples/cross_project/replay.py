"""Combine actual ToolSlice projection with AsOf Guard evidence regression."""
import argparse
import json
from pathlib import Path
from importlib.metadata import version

from asof_guard import Corpus, capture_suite, grade_suite
from toolslice import compile_policy, encode


def historical_tool(rows, query):
    # Independent retrieval from the same frozen source records, no gold.
    same_fact = [r for r in rows if r["fact"] == query["fact"]]
    eligible = [
        r for r in same_fact
        if r["effective_from"] <= query["effective_on"]
        and (not r.get("effective_to") or query["effective_on"] < r["effective_to"])
        and r["known_from"] <= query["known_on"]
        and (not r.get("known_to") or query["known_on"] < r["known_to"])
    ]
    answer = eligible[0] if len(eligible) == 1 else None
    # Illustrative authorized application-only retrieval trace. No private
    # data or real model call. The answer stage doesn't need the diagnostics.
    return {"status": "answer" if answer else "abstain",
            "value": answer["value"] if answer else None,
            "source_ids": [answer["source_id"]] if answer else [],
            "retrieval_trace": {"query": dict(query), "eligible_candidates": len(eligible),
                                "inspected_versions": same_fact}}


def policy(value_type, *, preserve_evidence):
    fields = {"status": {"type": "string"}, "value": {"type": value_type, "nullable": True}}
    if preserve_evidence:
        fields["source_ids"] = {"type": "array", "items": {"type": "string"}}
    return {"type": "object", "fields": fields}


def capture_pipeline(rows, *, value_type, mode, max_bytes=None):
    corpus = Corpus.from_json(rows)
    if mode not in ("raw", "preserve", "value-only"):
        raise ValueError("unknown projection mode")
    contract = (None if mode == "raw" else
                compile_policy(policy(value_type, preserve_evidence=mode == "preserve")))
    totals = {"source_bytes": 0, "output_bytes": 0}

    def respond(q):
        raw = historical_tool(rows, q)
        if contract is None:
            visible = raw
            size = len(encode(raw))
            totals["source_bytes"] += size
            totals["output_bytes"] += size
        else:
            result = contract.project(raw, max_bytes=max_bytes)
            visible = result.value
            totals["source_bytes"] += result.source_bytes
            totals["output_bytes"] += result.output_bytes
        # The scripted answer stage uses exactly the information sent to it,
        # never reconstructs a source ID from oracle labels or hidden trace.
        return {"status": visible["status"], "value": visible["value"],
                "source_ids": visible.get("source_ids", [])}

    capture = capture_suite(corpus, respond)
    report = grade_suite(corpus, capture, require_complete=True)
    return {"bytes": totals, **report["summary"], "coverage_complete": report["coverage"]["complete"],
            "correct_value_wrong_evidence": sum(r["value_ok"] and not r["evidence_ok"]
                                                for r in report["results"])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corpus", type=Path)
    p.add_argument("--value-type", required=True, choices=("integer", "string"))
    args = p.parse_args()
    rows = json.loads(args.corpus.read_text(encoding="utf-8"))
    print(json.dumps({"versions": {"asof-guard": version("asof-guard"), "toolslice": version("toolslice")},
                      "modes": {mode: capture_pipeline(rows, value_type=args.value_type, mode=mode)
                                for mode in ("raw", "preserve", "value-only")}}, indent=2))


if __name__ == "__main__":
    main()
