"""Framework-independent synchronous and asynchronous application capture."""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from .core import ContractError, Corpus, _normalize_response
from .plan import _planned_cases


class CaptureError(RuntimeError):
    """An application call failed or did not return a valid response contract."""

    def __init__(self, case_id: str, reason: str):
        self.case_id = case_id
        self.reason = reason
        super().__init__(f"capture failed for {case_id}: {reason}")


def capture_suite(corpus: Corpus, respond: Callable[[dict[str, str]], dict[str, Any]],
                  *, limit: int = 10000, query_plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run one synchronous application call per generated boundary or explicit plan query.

    Preflight the full matrix or explicit plan and case limit before invoking the callback. The
    callback receives a fresh query dict, never an expected answer. Snapshot
    the returned structured response so later mutations cannot change results.
    Abort on errors without silently skipping cases or substituting abstentions.
    Caller owns model/API cost, timeouts, retries and any side effects.
    """
    if not callable(respond):
        raise ContractError("respond must be callable")
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("capture requires a nonempty boundary matrix")
    observations = []
    for case in cases:
        case_id = case["case_id"]
        query = case["query"]
        try:
            response = respond(dict(query))
        except Exception as exc:
            raise CaptureError(case_id, "CALL_FAILED") from exc
        try:
            response = _normalize_response(response)
        except ContractError as exc:
            raise CaptureError(case_id, "INVALID_RESPONSE") from exc
        observations.append({"case_id": case_id, "query": query, "response": response})
    return {"corpus_sha256": corpus.sha256, "observations": observations}


async def capture_suite_async(
    corpus: Corpus,
    respond: Callable[[dict[str, str]], Awaitable[dict[str, Any]]],
    *,
    limit: int = 10000,
    max_concurrency: int = 1,
    query_plan: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Capture complete observations with a bounded number of async workers.

    Validate the case count and concurrency before calls. Output order follows
    generated cases, not completion order. On failure, stop scheduling work
    and cancel/await the remaining workers; do not return a partial suite.
    Cancellation is cooperative and cannot undo requests already sent.
    No implicit retries, timeouts, threads, model calls or network requests.
    """
    if not callable(respond):
        raise ContractError("respond must be callable")
    if type(max_concurrency) is not int or max_concurrency < 1:
        raise ContractError("max_concurrency must be a positive integer")
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("capture requires a nonempty boundary matrix")
    observations: list[dict[str, Any] | None] = [None] * len(cases)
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
                except Exception as exc:
                    raise CaptureError(case_id, "CALL_FAILED") from exc
                try:
                    response = _normalize_response(response)
                except ContractError as exc:
                    raise CaptureError(case_id, "INVALID_RESPONSE") from exc
                observations[index] = {"case_id": case_id, "query": query, "response": response}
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
    if any(row is None for row in observations):
        raise ContractError("async capture ended incomplete")
    return {"corpus_sha256": corpus.sha256, "observations": observations}
