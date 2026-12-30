"""Independently captured context membership checks for emitted citations."""
from __future__ import annotations

from typing import Any

from .core import Corpus, ContractError, Query, fields, ident, _normalize_response
from .plan import _planned_cases
from .identity import check_capture_pair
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
                        query_plan: dict[str, Any] | None = None,
                        require_known_context: bool = False,
                        require_capture_id: bool = False) -> dict[str, Any]:
    """Require eligible citations AND membership in the actual model context.

    The context file must be captured independently from what was actually
    supplied to the model, after retrieval/filtering/budgeting, for the very
    same run as observations. Do not populate it from emitted citations or
    reference decisions. IDs and corpus digests are not authentication.
    This is exact ID membership, not textual entailment or provenance proof.
    Both files must cover the trusted query scope exactly once. If either
    contains an opaque capture_id, both must carry the same identifier.
    require_capture_id also refuses untagged legacy pairs. IDs detect
    accidental cross-run pairing, not deliberate tampering or provenance.

    Opt in to require_known_context when every captured evidence ID is
    catalogued in the trusted corpus. Reject unknown IDs and any revision
    first known after the cutoff, even when it is not cited. This tests
    knowledge leakage, not relevance or effective-date filtering of all
    context: earlier revisions and previously announced future policies
    may legitimately be included as background. It cannot inspect text
    that was not represented in the independently captured IDs.
    """
    if type(require_known_context) is not bool:
        raise ContractError("require_known_context must be boolean")
    fields(contexts, {"corpus_sha256", "contexts"}, {"capture_id"})
    bound = check_capture_pair(observations, contexts, require_capture_id)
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
        knowledge = {}
        if require_known_context:
            query = Query.from_dict(result["query"])
            visible = by_case.get(case_id, set())
            unknown = sorted(visible - corpus.by_id.keys())
            future = sorted(source_id for source_id in visible & corpus.by_id.keys()
                            if corpus.by_id[source_id].known_from > query.known_on)
            if unknown:
                issues.append("UNKNOWN_CONTEXT_SOURCE")
            if future:
                issues.append("FUTURE_CONTEXT_KNOWLEDGE")
            knowledge = {"context_knowledge_ok": present and not unknown and not future,
                         "unknown_context_source_ids": unknown,
                         "future_context_source_ids": future}
        results.append({**result, **knowledge, "base_passed": result["passed"],
                        "passed": result["passed"] and membership_ok and knowledge.get("context_knowledge_ok", True),
                        "context_present": present, "citations_in_context": membership_ok,
                        "citations_missing_from_context": absent, "issues": sorted(set(issues))})

    all_passed = base["coverage"]["complete"] and coverage["complete"] and all(r["passed"] for r in results)
    report = {"corpus_sha256": corpus.sha256, "all_passed": all_passed,
            "summary": {"total": len(results),
                        "base_passed": base["summary"]["passed"],
                        "value_correct": base["summary"]["value_correct"],
                        "evidence_correct": base["summary"]["evidence_correct"],
                        "citations_in_context": sum(r["citations_in_context"] for r in results),
                        "passed": sum(r["passed"] for r in results)},
            "observation_coverage": base["coverage"], "context_coverage": coverage, "results": results}
    if bound:
        report["matched_capture_id"] = True
    if require_known_context:
        report["require_known_context"] = True
        report["summary"]["known_context_passed"] = sum(r["context_knowledge_ok"] for r in results)
    return report
