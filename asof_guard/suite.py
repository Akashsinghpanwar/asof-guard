"""Grade a batch of actual observations and optionally enforce boundary coverage."""
from __future__ import annotations

from typing import Any
import hashlib
from .core import Corpus, ContractError, Query, canonical, fields, grade
from .plan import _planned_cases
from .identity import capture_id_from


def grade_suite(corpus: Corpus, data: dict[str, Any], *, require_complete: bool = False,
                limit: int = 10000, query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Check observations against an optionally exhaustive boundary matrix.

    Partial suites remain useful for custom queries. Complete mode compares the
    observed query IDs with the entire generated matrix, never with the
    expected answers claimed by the application. An explicit evaluator-owned
    query_plan always enforces exact coverage of its queries instead.
    """
    if type(require_complete) is not bool:
        raise ContractError("require_complete must be boolean")
    require_complete = require_complete or query_plan is not None
    fields(data, {"corpus_sha256", "observations"}, {"capture_id"})
    capture_id_from(data)
    if data["corpus_sha256"] != corpus.sha256:
        raise ContractError("corpus digest differs from the captured observations")
    observations = data["observations"]
    if not isinstance(observations, list) or (not observations and not require_complete):
        raise ContractError("observations must be a nonempty array (empty allowed in complete mode)")
    expected_ids = None
    if require_complete:
        expected_cases = _planned_cases(corpus, query_plan, limit=limit)
        expected_ids = {case["case_id"] for case in expected_cases}
        if not expected_ids:
            raise ContractError("complete mode requires a nonempty boundary matrix")
    seen: set[str] = set()
    results = []
    for row in observations:
        fields(row, {"query", "response"}, {"case_id"})
        query = Query.from_dict(row["query"])
        case_id = query.case_id
        if "case_id" in row and row["case_id"] != case_id:
            raise ContractError("case_id does not match query")
        if require_complete and case_id in seen:
            raise ContractError(f"duplicate observed query: {case_id}")
        seen.add(case_id)
        results.append({"case_id": case_id, "query": query.as_dict(),
                        **grade(corpus, query, row["response"])})
    summary = {"total": len(results), "passed": sum(x["passed"] for x in results),
               "value_correct": sum(x["value_ok"] for x in results),
               "evidence_correct": sum(x["evidence_ok"] for x in results)}
    report = {"corpus_sha256": corpus.sha256, "summary": summary, "results": results}
    if expected_ids is not None:
        missing = sorted(expected_ids - seen)
        unexpected = sorted(seen - expected_ids)
        report["coverage"] = {"complete": not missing and not unexpected,
                              "expected": len(expected_ids), "observed": len(seen),
                              "covered": len(expected_ids & seen),
                              "missing_case_ids": missing, "unexpected_case_ids": unexpected}
        if query_plan is not None:
            report["coverage"]["scope"] = "query_plan"
            report["coverage"]["plan_sha256"] = hashlib.sha256(canonical(
                {"corpus_sha256": corpus.sha256, "cases": expected_cases}).encode()).hexdigest()
    return report
