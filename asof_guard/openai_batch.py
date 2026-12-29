"""Offline adapter for text-only OpenAI Responses API Batch output.

No SDK, network requests, credentials, model selection or prompt construction.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

from .batch import _unique, _invalid_constant, assemble_batch
from .core import Corpus, ContractError, canonical, ident, _normalize_response
from .plan import _planned_cases


def openai_batch_plan(corpus: Corpus, *, run_id: str, limit: int = 10000,
                      query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Map trusted queries to run- and snapshot-scoped custom IDs, without gold.

    Choose a new run_id for each independent candidate/configuration/trial.
    IDs detect accidental mixing; they do not authenticate output.
    """
    run_id = ident(run_id)
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("batch plan requires at least one query")
    return {"corpus_sha256": corpus.sha256, "run_id": run_id, "cases": [
        {**case, "custom_id": hashlib.sha256(canonical(
            ["asof-guard/openai-responses-batch/v1", corpus.sha256, run_id,
             case["case_id"]]).encode("utf-8")).hexdigest()}
        for case in cases]}


def _decode(line: str):
    if not isinstance(line, str) or not line.strip():
        raise ContractError("expected a nonempty JSONL record")
    return json.loads(line, object_pairs_hook=_unique, parse_constant=_invalid_constant)


def _object(value, label):
    if not isinstance(value, dict):
        raise ContractError(f"expected {label} object")
    return value


def _answer(row):
    if row.get("error") is not None:
        raise ContractError("batch request failed")
    response = _object(row.get("response"), "response")
    if type(response.get("status_code")) is not int or response["status_code"] != 200:
        raise ContractError("batch request did not return HTTP 200")
    body = _object(response.get("body"), "response body")
    if body.get("object") != "response" or body.get("status") != "completed":
        raise ContractError("expected a completed Responses API response")
    if body.get("error") is not None or body.get("incomplete_details") is not None:
        raise ContractError("response contains an error or incomplete details")
    output = body.get("output")
    if not isinstance(output, list):
        raise ContractError("expected output array")
    messages = []
    for raw in output:
        item = _object(raw, "output item")
        if item.get("type") == "reasoning":
            continue
        if item.get("type") != "message":
            raise ContractError("unsupported non-message output item")
        if item.get("role") != "assistant" or item.get("status") != "completed":
            raise ContractError("expected completed assistant message")
        messages.append(item)
    if len(messages) != 1:
        raise ContractError("expected exactly one assistant message")
    content = messages[0].get("content")
    if not isinstance(content, list) or len(content) != 1:
        raise ContractError("expected exactly one message content item")
    part = _object(content[0], "message content")
    if part.get("type") != "output_text" or type(part.get("text")) is not str:
        raise ContractError("expected output_text, not refusal or other content")
    return _normalize_response(_decode(part["text"]))


def assemble_openai_batch(corpus: Corpus, lines: Iterable[str], *, run_id: str,
                          limit: int = 10000,
                          query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Convert unordered Batch output to normal trusted AsOf observations.

    Any error, refusal, malformed JSON, duplicate or unmatched ID aborts
    the whole import. Missing rows remain missing; require complete grading.
    No retry, repair, gold lookup or network call is made.
    """
    plan = openai_batch_plan(corpus, run_id=run_id, limit=limit, query_plan=query_plan)
    by_id = {case["custom_id"]: case["case_id"] for case in plan["cases"]}
    seen = set()
    converted = []
    for number, line in enumerate(lines, 1):
        try:
            row = _object(_decode(line), "batch row")
            custom_id = ident(row.get("custom_id"))
            if custom_id not in by_id:
                raise ContractError("unknown custom_id for this corpus, run and plan")
            if custom_id in seen:
                raise ContractError("duplicate custom_id")
            seen.add(custom_id)
            converted.append(canonical({"corpus_sha256": corpus.sha256,
                                        "case_id": by_id[custom_id],
                                        "response": _answer(row)}))
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise ContractError(f"OpenAI batch line {number}: {exc}") from exc
    return assemble_batch(corpus, converted, limit=limit, query_plan=query_plan)
