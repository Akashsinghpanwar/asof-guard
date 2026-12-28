"""Paired comparison of two captured suites on the same frozen corpus."""
from __future__ import annotations

from typing import Any

from .core import Corpus
from .suite import grade_suite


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
    if not comparable:
        return report

    old_by_id = {row["case_id"]: row for row in old["results"]}
    new_by_id = {row["case_id"]: row for row in new["results"]}
    counts = {name: {"improved": 0, "regressed": 0, "unchanged": 0}
              for name in ("value", "evidence", "full")}
    changed = []
    for case_id in sorted(old_by_id):
        previous, current = old_by_id[case_id], new_by_id[case_id]
        changes = {}
        for dimension, key in (("value", "value_ok"), ("evidence", "evidence_ok"),
                               ("full", "passed")):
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
    report["no_regressions"] = not any(counts[name]["regressed"] for name in ("value", "evidence"))
    return report
