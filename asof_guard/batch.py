"""Assemble external responses against evaluator-owned boundary queries."""
from __future__ import annotations

from typing import Iterable, Any

from .core import Corpus, ContractError, fields, ident, _normalize_response
from .plan import _planned_cases
from .json_input import bounded_loads
from .identity import validate_capture_id
from .context import _context_ids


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
                   query_plan: dict[str, Any] | None = None, capture_id: str | None = None) -> dict[str, Any]:
    """Join JSONL responses by digest and case ID, in evaluator query order.

    With query_plan, join against its exact trusted queries instead of the
    generated boundary matrix. Supply the same plan when grading.

    Each row must carry corpus_sha256, case_id and response only. If
    capture_id is specified, require that identifier on every row as well;
    preserve it on the exported artifact. Never retag an unbound row.
    Unknown/duplicate IDs, stale digests and invalid rows abort the entire
    assembly. Missing rows remain missing; grade with require_complete=True
    to report coverage failures. No candidate-authored query or gold fields
    are accepted. Assembly validates structure, not factual accuracy.
    """
    if capture_id is not None:
        validate_capture_id(capture_id)
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("assembly requires a nonempty boundary matrix")
    queries = {case["case_id"]: case["query"] for case in cases}
    responses = _validated_rows(corpus, queries, lines, "response", _normalize_response, capture_id)
    result = {"corpus_sha256": corpus.sha256, "observations": [
        {"case_id": case_id, "query": query, "response": responses[case_id]}
        for case_id, query in queries.items() if case_id in responses
    ]}
    if capture_id is not None:
        result["capture_id"] = capture_id
    return result


def assemble_context_batch(corpus: Corpus, lines: Iterable[str], *, capture_id: str,
                           limit: int = 10000, query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Assemble independently captured context IDs from one tagged execution.

    Each row has exactly corpus_sha256, capture_id, case_id and source_ids.
    Unknown or future source IDs are retained for strict knowledge grading.
    Duplicate or invalid IDs, mixed runs or invalid rows refuse the import.
    Missing rows stay missing (an explicitly empty list means captured empty
    context). No candidate query fields, answers, gold or raw text accepted.
    Grade with the original scope and require_capture_id=True. The run ID
    is a cross-file consistency check, not proof of actual provenance.
    """
    validate_capture_id(capture_id)
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("context assembly requires a nonempty boundary matrix")
    queries = {case["case_id"]: case["query"] for case in cases}
    contexts = _validated_rows(corpus, queries, lines, "source_ids", _context_ids, capture_id)
    return {"corpus_sha256": corpus.sha256, "capture_id": capture_id, "contexts": [
        {"case_id": case_id, "source_ids": contexts[case_id]}
        for case_id in queries if case_id in contexts
    ]}


def pending_batch_queries(corpus: Corpus, lines: Iterable[str], *,
                          limit: int = 10000,
                          query_plan: dict[str, Any] | None = None, capture_id: str | None = None) -> dict[str, Any]:
    """Return only query IDs absent from a structurally valid partial JSONL run.

    Validate existing responses with the exact same decoder and identity
    checks as assembly. Never grade or filter on answer quality. An empty
    result means every ID was captured, not that the responses are correct.
    Keep the original corpus/plan and candidate configuration fixed and
    grade the merged observations against the original scope. When tagged,
    require the original capture_id on every existing row; the query-only
    output retains its ordinary schema, so keep that run ID separately.
    """
    if capture_id is not None:
        validate_capture_id(capture_id)
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("pending queries require a nonempty boundary matrix")
    queries = {case["case_id"]: case["query"] for case in cases}
    responses = _validated_rows(corpus, queries, lines, "response", _normalize_response, capture_id)
    return {"corpus_sha256": corpus.sha256, "cases": [
        case for case in cases if case["case_id"] not in responses
    ]}


def _validated_rows(corpus: Corpus, queries: dict, lines: Iterable[str], payload, normalize, capture_id) -> dict:
    responses = {}
    required = {"corpus_sha256", "case_id", payload}
    if capture_id is not None:
        required.add("capture_id")
    for number, line in enumerate(lines, 1):
        try:
            if not isinstance(line, str) or not line.strip():
                raise ContractError("expected a nonempty JSONL record")
            row = bounded_loads(line, object_pairs_hook=_unique, parse_constant=_invalid_constant)
            fields(row, required)
            if capture_id is not None and validate_capture_id(row["capture_id"]) != capture_id:
                raise ContractError("capture ID differs from the expected execution")
            if row["corpus_sha256"] != corpus.sha256:
                raise ContractError("corpus digest differs from the trusted corpus")
            case_id = ident(row["case_id"])
            if case_id not in queries:
                raise ContractError("unknown case ID")
            if case_id in responses:
                raise ContractError("duplicate case ID")
            responses[case_id] = normalize(row[payload])
        except (ValueError, UnicodeError, RecursionError) as exc:
            if capture_id is not None:
                # Untrusted property names or parser snippets may contain data.
                raise ContractError(f"tagged batch line {number}: invalid row or capture identity") from None
            raise ContractError(f"batch line {number}: {exc}") from exc
    return responses
