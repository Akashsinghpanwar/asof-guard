"""Independently captured context membership checks for emitted citations."""
from __future__ import annotations

from typing import Any

from .core import Corpus, ContractError, fields, ident, _normalize_response
from .plan import _planned_cases
from .suite import grade_suite


def _context_ids(values: Any) -> list[str]:
    if not isinstance(values, list):
        raise ContractError("context source_ids must be an array")
    ids = [ident(value) for value in values]
    if len(set(ids)) != len(ids):
        raise ContractError("duplicate context source_id; deduplicate actual context IDs")
    return ids


def grade_context_suite(corpus: Corpus, observations: dict[str, Any],
                        contexts: dict[str, Any], *, limit: int = 10000,
                        query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Require eligible citations AND membership in the actual model context.

    The context file must be captured independently from what was actually
    supplied to the model, after retrieval/filtering/budgeting, for the very
    same run as observations. Do not populate it from emitted citations or
    reference decisions. IDs and corpus digests are not authentication.
    This is exact ID membership, not textual entailment or provenance proof.
    Both files must cover the trusted query scope exactly once.
    """
    fields(contexts, {"corpus_sha256", "contexts"})
    if contexts["corpus_sha256"] != corpus.sha256:
        raise ContractError("context corpus digest differs from trusted corpus")
    if not isinstance(contexts["contexts"], list):
        raise ContractError("contexts must be an array")
    by_case = {}
    for row in contexts["contexts"]:
        fields(row, {"case_id", "source_ids"})
        case_id = ident(row["case_id"])
        if case_id in by_case:
            raise ContractError("duplicate context case_id")
        by_case[case_id] = set(_context_ids(row["source_ids"]))

    cases = _planned_cases(corpus, query_plan, limit=limit)
    expected = {case["case_id"] for case in cases}
    base = grade_suite(corpus, observations, require_complete=True, limit=limit, query_plan=query_plan)
    observed_context = set(by_case)
    missing = sorted(expected - observed_context)
    unexpected = sorted(observed_context - expected)
    coverage = {"complete": not missing and not unexpected,
                "expected": len(expected), "observed": len(observed_context),
                "covered": len(expected & observed_context),
                "missing_case_ids": missing, "unexpected_case_ids": unexpected}
    results = []
    # grade_suite preserves the observation order and validates query identity.
    for row, result in zip(observations["observations"], base["results"]):
        case_id = result["case_id"]
        cited = set(_normalize_response(row["response"])["source_ids"])
        present = case_id in by_case
        absent = sorted(cited - by_case[case_id]) if present else []
        membership_ok = present and not absent
        issues = list(result["issues"])
        if not present:
            issues.append("MISSING_CONTEXT")
        elif absent:
            issues.append("CITATION_NOT_IN_CONTEXT")
        results.append({**result, "base_passed": result["passed"],
                        "passed": result["passed"] and membership_ok,
                        "context_present": present, "citations_in_context": membership_ok,
                        "citations_missing_from_context": absent, "issues": sorted(set(issues))})

    all_passed = base["coverage"]["complete"] and coverage["complete"] and all(r["passed"] for r in results)
    return {"corpus_sha256": corpus.sha256, "all_passed": all_passed,
            "summary": {"total": len(results),
                        "base_passed": base["summary"]["passed"],
                        "value_correct": base["summary"]["value_correct"],
                        "evidence_correct": base["summary"]["evidence_correct"],
                        "citations_in_context": sum(r["citations_in_context"] for r in results),
                        "passed": sum(r["passed"] for r in results)},
            "observation_coverage": base["coverage"], "context_coverage": coverage, "results": results}
