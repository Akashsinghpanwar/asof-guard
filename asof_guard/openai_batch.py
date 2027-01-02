"""Offline adapter for text-only OpenAI Responses and Chat Completions Batch output.

No SDK, network requests, credentials, model selection or prompt construction.
"""
from __future__ import annotations

import hashlib
from typing import Any, Iterable

from .batch import _unique, _invalid_constant, assemble_batch
from .core import Corpus, ContractError, canonical, ident, _normalize_response
from .plan import _planned_cases
from .json_input import bounded_loads
from .identity import validate_capture_id


def openai_batch_plan(corpus: Corpus, *, run_id: str, limit: int = 10000,
                      query_plan: dict[str, Any] | None = None,
                      capture_id: str | None = None,
                      endpoint: str = "responses") -> dict[str, Any]:
    """Map trusted queries to run- and snapshot-scoped custom IDs, without gold.

    Choose a new run_id for each independent candidate/configuration/trial.
    IDs detect accidental mixing; they do not authenticate output.
    Optional capture_id binds the custom IDs to the acquisition and exact scope.
    Generate it before building requests and use it in independent context logs.
    Select the endpoint before acquisition; Chat Completions IDs are distinct
    from Responses IDs, including when run, corpus and capture otherwise match.
    """
    if type(endpoint) is not str or endpoint not in ("responses", "chat-completions"):
        raise ContractError("unsupported OpenAI batch endpoint")
    run_id = ident(run_id)
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("batch plan requires at least one query")
    # Preserve byte-identical historical Responses ID namespaces and plan
    # shape. Chat Completions has its own pre-acquisition namespace.
    namespace = "asof-guard/openai-" + endpoint + "-batch"
    prefix = [namespace + "/v1", corpus.sha256, run_id]
    result = {"corpus_sha256": corpus.sha256, "run_id": run_id}
    if endpoint != "responses":
        result["endpoint"] = endpoint
    if capture_id is not None:
        # A different namespace prevents assigning a capture ID after acquisition.
        # Bind to the entire case scope, not just the overlapping individual case.
        validate_capture_id(capture_id)
        scope = sorted(case["case_id"] for case in cases)
        scope_sha256 = hashlib.sha256(canonical(scope).encode("utf-8")).hexdigest()
        prefix = [namespace + "/v2", corpus.sha256, run_id,
                  capture_id, scope_sha256]
        result["capture_id"] = capture_id
    result["cases"] = [
        {**case, "custom_id": hashlib.sha256(canonical(
            [*prefix, case["case_id"]]).encode("utf-8")).hexdigest()}
        for case in cases]
    return result


def _decode(line: str):
    if not isinstance(line, str) or not line.strip():
        raise ContractError("expected a nonempty JSONL record")
    return bounded_loads(line, object_pairs_hook=_unique, parse_constant=_invalid_constant)


def _object(value, label):
    if not isinstance(value, dict):
        raise ContractError(f"expected {label} object")
    return value


def _answer(row, endpoint):
    if row.get("error") is not None:
        raise ContractError("batch request failed")
    response = _object(row.get("response"), "response")
    if type(response.get("status_code")) is not int or response["status_code"] != 200:
        raise ContractError("batch request did not return HTTP 200")
    body = _object(response.get("body"), "response body")
    if endpoint == "chat-completions":
        return _chat_answer(body)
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


def _chat_answer(body):
    if body.get("object") != "chat.completion" or body.get("error") is not None:
        raise ContractError("expected a completed Chat Completions body")
    choices = body.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise ContractError("expected exactly one Chat Completions choice")
    choice = _object(choices[0], "choice")
    if (type(choice.get("index")) is not int or choice["index"] != 0
            or choice.get("finish_reason") != "stop"):
        raise ContractError("expected a stopped single assistant text choice")
    message = _object(choice.get("message"), "message")
    if (message.get("role") != "assistant" or type(message.get("content")) is not str
            or message.get("refusal") is not None or message.get("function_call") is not None
            or message.get("tool_calls") not in (None, [])
            or message.get("audio") is not None):
        raise ContractError("expected assistant text, not refusal, tool calls or audio")
    return _normalize_response(_decode(message["content"]))


def assemble_openai_batch(corpus: Corpus, lines: Iterable[str], *, run_id: str,
                          limit: int = 10000,
                          query_plan: dict[str, Any] | None = None,
                          capture_id: str | None = None,
                          endpoint: str = "responses") -> dict[str, Any]:
    """Convert unordered Batch output to normal trusted AsOf observations.

    Any error, refusal, malformed JSON, duplicate or unmatched ID aborts
    the whole import. Missing rows remain missing; require complete grading.
    No retry, repair, gold lookup or network call is made.
    With capture_id, only IDs generated with that acquisition-time binding
    and full original scope are accepted. They cannot be retroactively tagged.
    The endpoint must be the same one selected for the original batch plan.
    """
    plan = openai_batch_plan(corpus, run_id=run_id, limit=limit, query_plan=query_plan,
                            capture_id=capture_id, endpoint=endpoint)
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
            converted_row = {"corpus_sha256": corpus.sha256,
                             "case_id": by_id[custom_id],
                             "response": _answer(row, endpoint)}
            if capture_id is not None:
                converted_row["capture_id"] = capture_id
            converted.append(canonical(converted_row))
        except (ValueError, UnicodeError, RecursionError) as exc:
            if capture_id is not None or endpoint == "chat-completions":
                raise ContractError(f"OpenAI batch line {number}: invalid row or capture identity") from None
            raise ContractError(f"OpenAI batch line {number}: {exc}") from exc
    return assemble_batch(corpus, converted, limit=limit, query_plan=query_plan,
                          capture_id=capture_id)
