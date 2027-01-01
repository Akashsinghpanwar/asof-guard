"""Framework-independent synchronous and asynchronous application capture."""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from .core import ContractError, Corpus, _normalize_response, fields
from .context import _context_ids
from .plan import _planned_cases
from .identity import validate_capture_id


class CaptureError(RuntimeError):
    """An application call failed or did not return a valid response contract.

    Capture wrappers suppress chained callback/validation messages in the
    ordinary traceback. The original context and frame locals are not a
    sanitization boundary; keep raw exception objects/logs private.
    """

    def __init__(self, case_id: str, reason: str):
        self.case_id = case_id
        self.reason = reason
        super().__init__(f"capture failed for {case_id}: {reason}")


def capture_suite(corpus: Corpus, respond: Callable[[dict[str, str]], dict[str, Any]],
                  *, limit: int = 10000, query_plan: dict[str, Any] | None = None,
                  capture_id: str | None = None) -> dict[str, Any]:
    """Run one synchronous application call per generated boundary or explicit plan query.

    Preflight the full matrix or explicit plan and case limit before invoking the callback. The
    callback receives a fresh query dict, never an expected answer. Snapshot
    the returned structured response so later mutations cannot change results.
    Abort on errors without silently skipping cases or substituting abstentions.
    Caller owns model/API cost, timeouts, retries and any side effects.
    Optionally tag observations with a unique evaluator-owned opaque capture
    ID for a separately recorded context artifact. This does not prove
    provenance; carry the same ID at actual acquisition on both paths.
    """
    if capture_id is not None:
        validate_capture_id(capture_id)
    return _capture_sync(corpus, respond, limit=limit, query_plan=query_plan, contextual=False,
                         capture_id=capture_id)


def capture_context_suite(
    corpus: Corpus, respond: Callable[[dict[str, str]], dict[str, Any]], *,
    limit: int = 10000, query_plan: dict[str, Any] | None = None,
    capture_id: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Capture a response and independently recorded context IDs per query.

    The callback receives only fresh query data and returns exactly
    {"response": structured_response, "context_source_ids": [actual IDs]}.
    The application must record IDs from the same execution at the actual
    input boundary, not infer them from the response or oracle. No partial
    captures, fallback, authentication or implicit external calls.
    Returns (observations_file, contexts_file) for grade_context_suite.
    Optionally bind both files to the caller's unique opaque run identifier
    (e.g. uuid.uuid4().hex); validate before any application calls.
    """
    if capture_id is not None:
        validate_capture_id(capture_id)
    return _capture_sync(corpus, respond, limit=limit, query_plan=query_plan, contextual=True,
                         capture_id=capture_id)


def _capture_row(case, raw, contextual):
    case_id, query = case["case_id"], case["query"]
    context = None
    if contextual:
        try:
            fields(raw, {"response", "context_source_ids"})
            context = {"case_id": case_id, "source_ids": _context_ids(raw["context_source_ids"])}
        except ContractError:
            raise CaptureError(case_id, "INVALID_CONTEXT") from None
        raw = raw["response"]
    try:
        response = _normalize_response(raw)
    except ContractError:
        raise CaptureError(case_id, "INVALID_RESPONSE") from None
    return ({"case_id": case_id, "query": query, "response": response}, context)


def _capture_result(corpus, rows, contextual, capture_id=None):
    observations = {"corpus_sha256": corpus.sha256, "observations": [r[0] for r in rows]}
    if capture_id is not None:
        observations["capture_id"] = capture_id
    if not contextual:
        return observations
    contexts = {"corpus_sha256": corpus.sha256, "contexts": [r[1] for r in rows]}
    if capture_id is not None:
        contexts["capture_id"] = capture_id
    return observations, contexts


def _capture_sync(corpus, respond, *, limit, query_plan, contextual, capture_id=None):
    if not callable(respond):
        raise ContractError("respond must be callable")
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("capture requires a nonempty boundary matrix")
    rows = []
    for case in cases:
        try:
            raw = respond(dict(case["query"]))
        except Exception:
            raise CaptureError(case["case_id"], "CALL_FAILED") from None
        rows.append(_capture_row(case, raw, contextual))
    return _capture_result(corpus, rows, contextual, capture_id)


async def capture_suite_async(
    corpus: Corpus,
    respond: Callable[[dict[str, str]], Awaitable[dict[str, Any]]],
    *,
    limit: int = 10000,
    max_concurrency: int = 1,
    query_plan: dict[str, Any] | None = None,
    capture_id: str | None = None,
) -> dict[str, Any]:
    """Capture complete observations with a bounded number of async workers.

    Validate the case count and concurrency before calls. Output order follows
    generated cases, not completion order. On failure, stop scheduling work
    and cancel/await the remaining workers; do not return a partial suite.
    Cancellation is cooperative and cannot undo requests already sent.
    No implicit retries, timeouts, threads, model calls or network requests.
    Optionally bind observations to a separately acquired context artifact
    with the same evaluator-owned opaque capture ID.
    """
    if capture_id is not None:
        validate_capture_id(capture_id)
    return await _capture_async(corpus, respond, limit=limit, max_concurrency=max_concurrency,
                                query_plan=query_plan, contextual=False, capture_id=capture_id)


async def capture_context_suite_async(
    corpus: Corpus, respond: Callable[[dict[str, str]], Awaitable[dict[str, Any]]], *,
    limit: int = 10000, max_concurrency: int = 1, query_plan: dict[str, Any] | None = None,
    capture_id: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Bounded async variant of capture_context_suite; same-run pairs stay aligned."""
    if capture_id is not None:
        validate_capture_id(capture_id)
    return await _capture_async(corpus, respond, limit=limit, max_concurrency=max_concurrency,
                                query_plan=query_plan, contextual=True, capture_id=capture_id)


async def _capture_async(corpus, respond, *, limit, max_concurrency, query_plan, contextual, capture_id=None):
    if not callable(respond):
        raise ContractError("respond must be callable")
    if type(max_concurrency) is not int or max_concurrency < 1:
        raise ContractError("max_concurrency must be a positive integer")
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("capture requires a nonempty boundary matrix")
    rows = [None] * len(cases)
    work = iter(enumerate(cases))
    stopping = False

    async def worker() -> None:
        nonlocal stopping
        try:
            while not stopping:
                assignment = next(work, None)  # no await: one worker claims each case
                if assignment is None:
                    return
                index, case = assignment
                case_id, query = case["case_id"], case["query"]
                try:
                    response = await respond(dict(query))
                except Exception:
                    raise CaptureError(case_id, "CALL_FAILED") from None
                rows[index] = _capture_row(case, response, contextual)
        except BaseException:
            stopping = True
            raise

    workers = [asyncio.create_task(worker()) for _ in range(min(max_concurrency, len(cases)))]
    try:
        await asyncio.gather(*workers)
    except BaseException:
        stopping = True
        for task in workers:
            if not task.done():
                task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
        raise
    if any(row is None for row in rows):
        raise ContractError("async capture ended incomplete")
    return _capture_result(corpus, rows, contextual, capture_id)
