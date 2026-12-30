"""Paired comparison of two captured suites on the same frozen corpus."""
from __future__ import annotations

from typing import Any

from .core import Corpus
from .suite import grade_suite
from .context import grade_context_suite


def compare_suites(corpus: Corpus, baseline: dict[str, Any], candidate: dict[str, Any], *,
                   limit: int = 10000, query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Check for newly failing value or evidence dimensions on matched case IDs.

    Both captures must cover the complete generated matrix or explicit query plan exactly once.
    Pre-existing failures do not cause a new regression, but they remain in the
    absolute summaries. Never infer stability from only an aggregate score.
    """
    old = grade_suite(corpus, baseline, require_complete=True, limit=limit, query_plan=query_plan)
    new = grade_suite(corpus, candidate, require_complete=True, limit=limit, query_plan=query_plan)
    comparable = old["coverage"]["complete"] and new["coverage"]["complete"]
    report = {
        "corpus_sha256": corpus.sha256,
        "comparable": comparable,
        "no_regressions": False,
        "baseline": {"summary": old["summary"], "coverage": old["coverage"]},
        "candidate": {"summary": new["summary"], "coverage": new["coverage"]},
        "transitions": None,
        "changed_cases": [],
    }
    return _paired_transitions(report, old, new,
                               (("value", "value_ok"), ("evidence", "evidence_ok"), ("full", "passed")))


def compare_context_suites(corpus: Corpus, baseline: dict[str, Any], baseline_contexts: dict[str, Any],
                           candidate: dict[str, Any], candidate_contexts: dict[str, Any], *,
                           limit: int = 10000, query_plan: dict[str, Any] | None = None,
                           require_known_context: bool = False,
                           require_capture_id: bool = False) -> dict[str, Any]:
    """Gate newly failing value, evidence or context membership per matched case.

    All four independently captured files must cover the same trusted scope.
    Contexts must come from the respective actual model inputs, not citations
    or reference decisions. A pass permits pre-existing failures and does not
    establish semantic entailment, authentication or causal use.
    The optional knowledge gate compares availability for every recorded
    evidence ID, including uncited IDs, under the same policy on both sides.
    Pre-existing knowledge failures remain visible but do not by themselves
    block a paired comparison.
    """
    old = grade_context_suite(corpus, baseline, baseline_contexts, limit=limit, query_plan=query_plan,
                              require_known_context=require_known_context, require_capture_id=require_capture_id)
    new = grade_context_suite(corpus, candidate, candidate_contexts, limit=limit, query_plan=query_plan,
                              require_known_context=require_known_context, require_capture_id=require_capture_id)
    keys = ("observation_coverage", "context_coverage")
    report = {
        "corpus_sha256": corpus.sha256,
        "comparable": all(item[key]["complete"] for item in (old, new) for key in keys),
        "no_regressions": False,
        "baseline": {key: old[key] for key in ("summary", *keys)},
        "candidate": {key: new[key] for key in ("summary", *keys)},
        "transitions": None,
        "changed_cases": [],
    }
    dimensions = (("value", "value_ok"), ("evidence", "evidence_ok"), ("context", "citations_in_context"))
    if old.get("matched_capture_id") or new.get("matched_capture_id"):
        report["matched_capture_ids"] = {"baseline": bool(old.get("matched_capture_id")),
                                         "candidate": bool(new.get("matched_capture_id"))}
    if require_known_context:
        report["require_known_context"] = True
        dimensions += (("knowledge", "context_knowledge_ok"),)
    return _paired_transitions(report, old, new, dimensions + (("full", "passed"),))


def _paired_transitions(report, old, new, dimensions):
    if not report["comparable"]:
        return report

    old_by_id = {row["case_id"]: row for row in old["results"]}
    new_by_id = {row["case_id"]: row for row in new["results"]}
    counts = {name: {"improved": 0, "regressed": 0, "unchanged": 0}
              for name, _ in dimensions}
    changed = []
    for case_id in sorted(old_by_id):
        previous, current = old_by_id[case_id], new_by_id[case_id]
        changes = {}
        for dimension, key in dimensions:
            if previous[key] == current[key]:
                change = "unchanged"
            else:
                change = "improved" if current[key] else "regressed"
            counts[dimension][change] += 1
            if change != "unchanged":
                changes[dimension] = change
        if changes:
            changed.append({"case_id": case_id, "query": current["query"],
                            "changes": changes, "baseline_issues": previous["issues"],
                            "candidate_issues": current["issues"]})
    report["transitions"] = counts
    report["changed_cases"] = changed
    report["no_regressions"] = not any(counts[name]["regressed"] for name in counts if name != "full")
    return report
