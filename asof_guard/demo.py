"""Bundled synthetic demonstration, not a model benchmark."""
from __future__ import annotations

from importlib.resources import files
import json

from .core import Corpus, Query, grade
from .capture import capture_suite
from .suite import grade_suite


def load_demo_corpus():
    return json.loads(files("asof_guard").joinpath("demo_corpus.json").read_text(encoding="utf-8"))


def retrieve(rows, query, *, point_in_time):
    """Simulate effective-time lookup with/without knowledge-time filtering."""
    candidates = []
    for row in rows:
        if row["fact"] != query["fact"]:
            continue
        effective = query["effective_on"]
        if effective < row["effective_from"] or (row.get("effective_to") and effective >= row["effective_to"]):
            continue
        if point_in_time:
            known = query["known_on"]
            if known < row["known_from"] or (row.get("known_to") and known >= row["known_to"]):
                continue
        candidates.append(row)
    if not candidates or (point_in_time and len(candidates) != 1):
        return {"status": "abstain", "source_ids": []}
    # A common bug: use the most recently published candidate even when
    # the question asks about an earlier knowledge cutoff.
    selected = max(candidates, key=lambda r: (r["known_from"], r["effective_from"], r["source_id"]))
    return {"status": "answer", "value": selected["value"], "source_ids": [selected["source_id"]]}


def capture(rows, *, point_in_time):
    corpus = Corpus.from_json(rows)
    return capture_suite(corpus, lambda query: retrieve(rows, query, point_in_time=point_in_time))



def demo_report():
    rows = load_demo_corpus()
    corpus = Corpus.from_json(rows)
    sample_query = {"fact": "refund_days", "effective_on": "2026-02-10",
                    "known_on": "2026-02-10"}
    query = Query.from_dict(sample_query)
    reports = {}
    sample = {"query": sample_query}
    for name, point_in_time in [("effective_only", False), ("as_of", True)]:
        observed = retrieve(rows, sample_query, point_in_time=point_in_time)
        sample[name] = {"response": observed, **grade(corpus, query, observed)}
        full = grade_suite(corpus, capture(rows, point_in_time=point_in_time),
                           require_complete=True)
        reports[name] = {**full["summary"], "coverage_complete": full["coverage"]["complete"],
                         "correct_value_wrong_evidence": sum(
                             r["value_ok"] and not r["evidence_ok"] for r in full["results"])}
    return {"fixture": "synthetic_refund_policy", "corpus_sha256": corpus.sha256,
            "sample": sample, "boundary_replay": reports}


def render_demo(report):
    sample = report["sample"]
    bad, good = sample["effective_only"], sample["as_of"]
    comparison = report["boundary_replay"]
    def view(result):
        return (str(result["response"]["value"]) + " days, " +
                ", ".join(result["response"]["source_ids"]))
    baseline, fixed = comparison["effective_only"], comparison["as_of"]
    return "\n".join([
        "AsOf Guard | Offline synthetic demonstration",
        "Question: What refund window applied on 2026-02-10, as known that day?",
        f"Effective-date only: {view(bad)}",
        f"  Value: {'PASS' if bad['value_ok'] else 'FAIL'} | Evidence: {'PASS' if bad['evidence_ok'] else 'FAIL'}",
        "  " + ", ".join(bad["issues"]),
        f"Both dates: {view(good)}",
        f"  Value: {'PASS' if good['value_ok'] else 'FAIL'} | Evidence: {'PASS' if good['evidence_ok'] else 'FAIL'}",
        "",
        f"Full boundary replay: {baseline['passed']}/{baseline['total']} -> {fixed['passed']}/{fixed['total']}",
        f"Baseline correct value, wrong evidence: {baseline['correct_value_wrong_evidence']}",
        "This is a scripted retrieval example, not an LLM accuracy test.",
    ])
