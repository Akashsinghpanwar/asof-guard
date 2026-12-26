"""Framework-independent synchronous capture of application responses."""
from __future__ import annotations

from typing import Any, Callable

from .core import ContractError, Corpus, _normalize_response


class CaptureError(RuntimeError):
    """An application call failed or did not return a valid response contract."""

    def __init__(self, case_id: str, reason: str):
        self.case_id = case_id
        self.reason = reason
        super().__init__(f"capture failed for {case_id}: {reason}")


def capture_suite(corpus: Corpus, respond: Callable[[dict[str, str]], dict[str, Any]],
                  *, limit: int = 10000) -> dict[str, Any]:
    """Run one synchronous application call per generated boundary query.

    Preflight the full matrix and case limit before invoking the callback. The
    callback receives a fresh query dict, never an expected answer. Snapshot
    the returned structured response so later mutations cannot change results.
    Abort on errors without silently skipping cases or substituting abstentions.
    Caller owns model/API cost, timeouts, retries and any side effects.
    """
    if not callable(respond):
        raise ContractError("respond must be callable")
    cases = corpus.cases(limit=limit)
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
