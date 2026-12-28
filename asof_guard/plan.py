"""Explicit, evaluator-owned query plans for targeted regression coverage."""
from __future__ import annotations

from typing import Any

from .core import Corpus, ContractError, Query, fields


def _check_size(rows: Any, limit: int) -> None:
    if type(limit) is not int or limit < 1:
        raise ContractError("limit must be a positive integer")
    if not isinstance(rows, list) or not rows:
        raise ContractError("query plan must contain a nonempty array of queries")
    if len(rows) > limit:
        raise ContractError(f"query plan exceeds limit {limit}")


def make_query_plan(corpus: Corpus, queries: list[dict[str, Any]], *,
                    limit: int = 10000) -> dict[str, Any]:
    """Normalize explicit queries, bind to a corpus and compute stable IDs.

    No expected answer, status or citations are generated. Any valid fact
    identifier may be tested, including an absent fact to test abstention.
    """
    _check_size(queries, limit)
    cases = []
    seen = set()
    for raw in queries:
        query = Query.from_dict(raw)
        case_id = query.case_id
        if case_id in seen:
            raise ContractError("duplicate query in plan")
        seen.add(case_id)
        cases.append({"case_id": case_id, "query": query.as_dict()})
    return {"corpus_sha256": corpus.sha256, "cases": cases}


def _planned_cases(corpus: Corpus, query_plan: dict[str, Any] | None, *,
                   limit: int) -> list[dict[str, Any]]:
    """Validate and snapshot a plan, or return the generated boundary matrix."""
    if query_plan is None:
        return corpus.query_cases(limit=limit)
    fields(query_plan, {"corpus_sha256", "cases"})
    if query_plan["corpus_sha256"] != corpus.sha256:
        raise ContractError("query plan corpus digest differs from trusted corpus")
    cases = query_plan["cases"]
    _check_size(cases, limit)
    queries = []
    for case in cases:
        fields(case, {"case_id", "query"})
        queries.append(case["query"])
    normalized = make_query_plan(corpus, queries, limit=limit)["cases"]
    for original, current in zip(cases, normalized):
        if original["case_id"] != current["case_id"]:
            raise ContractError("query plan case_id does not match query")
    return normalized
