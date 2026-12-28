"""Local, evidence-specific debugging for actual emitted citation IDs."""
from __future__ import annotations

from collections import Counter
import json
from typing import Any

from .core import Corpus, Query, _citation_issues, _normalize_response, grade


def explain_response(corpus: Corpus, query: Query, observed: dict[str, Any]) -> dict[str, Any]:
    """Return the ordinary grade plus a per-citation eligibility explanation.

    Citation entries preserve original order and duplicate occurrences. They
    describe only the trusted record matching that ID, not model-generated
    provenance. Eligibility of one citation does not imply a passing answer
    (for instance an ambiguous reference corpus or extra citations).
    """
    response = _normalize_response(observed)
    result = grade(corpus, query, response)
    counts = Counter(response["source_ids"])
    citations = []
    for source_id in response["source_ids"]:
        record = corpus.by_id.get(source_id)
        issues = sorted(_citation_issues(record, query))
        item = {"source_id": source_id, "eligible": not issues,
                "duplicate": counts[source_id] > 1, "issues": issues,
                "record": None}
        if record is not None:
            details = record.as_dict()
            # No additional scalar values from ineligible or wrong-fact records.
            details.pop("value")
            details.pop("source_id")
            item["record"] = details
        citations.append(item)
    return {"corpus_sha256": corpus.sha256, "case_id": query.case_id,
            "query": query.as_dict(), "observed_status": response["status"],
            "grade": result, "citations": citations}


def render_explanation(report: dict[str, Any]) -> str:
    """Human-readable debugger output; JSON-escape untrusted identifiers."""
    q = report["query"]
    g = report["grade"]
    quote = lambda value: json.dumps(value, ensure_ascii=True)
    def interval(record, prefix):
        return "[" + record[prefix + "_from"] + ", " + (record[prefix + "_to"] or "unbounded") + ")"
    lines = [
        "AsOf Guard | Citation explanation",
        f"Fact: {quote(q['fact'])}",
        f"Effective on: {q['effective_on']} | Known on: {q['known_on']}",
        f"Value: {'PASS' if g['value_ok'] else 'FAIL'} | Evidence: {'PASS' if g['evidence_ok'] else 'FAIL'}",
        "Expected decision: " + g["expected"]["reason"],
        "Expected source IDs: " + quote(g["expected"]["source_ids"]),
        "Observed status: " + report["observed_status"],
        "Overall issues: " + (", ".join(g["issues"]) or "none"),
    ]
    if not report["citations"]:
        lines.append("No citations emitted.")
    for item in report["citations"]:
        lines.append("")
        lines.append("Citation: " + quote(item["source_id"]) +
                     (" (duplicate)" if item["duplicate"] else ""))
        lines.append("  Eligibility: " + ("eligible" if item["eligible"] else ", ".join(item["issues"])))
        rec = item["record"]
        if rec is not None:
            lines.append("  Fact: " + quote(rec["fact"]))
            lines.append("  Effective interval: " + interval(rec, "effective"))
            lines.append("  Knowledge interval: " + interval(rec, "known"))
        else:
            lines.append("  No matching record in the trusted corpus.")
    return "\n".join(lines)
