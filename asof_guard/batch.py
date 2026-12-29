"""Assemble external responses against evaluator-owned boundary queries."""
from __future__ import annotations

import json
from typing import Iterable, Any

from .core import Corpus, ContractError, fields, ident, _normalize_response
from .plan import _planned_cases


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ContractError(f"invalid JSON constant: {value}")


def assemble_batch(corpus: Corpus, lines: Iterable[str], *, limit: int = 10000,
                   query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Join JSONL responses by digest and case ID, in evaluator query order.

    With query_plan, join against its exact trusted queries instead of the
    generated boundary matrix. Supply the same plan when grading.

    Each row must carry corpus_sha256, case_id and response only.
    Unknown/duplicate IDs, stale digests and invalid rows abort the entire
    assembly. Missing rows remain missing; grade with require_complete=True
    to report coverage failures. No candidate-authored query or gold fields
    are accepted. Assembly validates structure, not factual accuracy.
    """
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("assembly requires a nonempty boundary matrix")
    queries = {case["case_id"]: case["query"] for case in cases}
    responses = _validated_responses(corpus, queries, lines)
    return {"corpus_sha256": corpus.sha256, "observations": [
        {"case_id": case_id, "query": query, "response": responses[case_id]}
        for case_id, query in queries.items() if case_id in responses
    ]}


def pending_batch_queries(corpus: Corpus, lines: Iterable[str], *,
                          limit: int = 10000,
                          query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return only query IDs absent from a structurally valid partial JSONL run.

    Validate existing responses with the exact same decoder and identity
    checks as assembly. Never grade or filter on answer quality. An empty
    result means every ID was captured, not that the responses are correct.
    Keep the original corpus/plan and candidate configuration fixed and
    grade the merged observations against the original scope.
    """
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("pending queries require a nonempty boundary matrix")
    queries = {case["case_id"]: case["query"] for case in cases}
    responses = _validated_responses(corpus, queries, lines)
    return {"corpus_sha256": corpus.sha256, "cases": [
        case for case in cases if case["case_id"] not in responses
    ]}


def _validated_responses(corpus: Corpus, queries: dict, lines: Iterable[str]) -> dict:
    responses = {}
    for number, line in enumerate(lines, 1):
        try:
            if not isinstance(line, str) or not line.strip():
                raise ContractError("expected a nonempty JSONL record")
            row = json.loads(line, object_pairs_hook=_unique, parse_constant=_invalid_constant)
            fields(row, {"corpus_sha256", "case_id", "response"})
            if row["corpus_sha256"] != corpus.sha256:
                raise ContractError("corpus digest differs from the trusted corpus")
            case_id = ident(row["case_id"])
            if case_id not in queries:
                raise ContractError("unknown case ID")
            if case_id in responses:
                raise ContractError("duplicate case ID")
            responses[case_id] = _normalize_response(row["response"])
        except (ValueError, UnicodeError) as exc:
            raise ContractError(f"batch line {number}: {exc}") from exc
    return responses
