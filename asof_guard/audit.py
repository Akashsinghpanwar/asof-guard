"""Preflight trusted evidence manifests before running an application."""
from __future__ import annotations

from typing import Any

from .core import Corpus, ContractError, Query


def audit_corpus(corpus: Corpus, *, limit: int = 10000) -> dict[str, Any]:
    """Count generated boundary queries and report ambiguous evidence.

    This is an evaluator-side reference audit, not an observed model test.
    No callback is invoked. No eligible record is an ordinary abstention,
    not proof that a source is missing; overlapping eligible revisions are
    reported with their query and IDs even if their values agree.
    """
    cases = corpus.query_cases(limit=limit)
    if not cases:
        raise ContractError("audit requires a nonempty boundary matrix")
    counts = {"ELIGIBLE_SOURCE": 0, "NO_ELIGIBLE_SOURCE": 0, "AMBIGUOUS_SOURCE": 0}
    conflicts = []
    for case in cases:
        decision = corpus.decide(Query.from_dict(case["query"]))
        counts[decision.reason] += 1
        if decision.reason == "AMBIGUOUS_SOURCE":
            conflicts.append({**case, "source_ids": list(decision.source_ids)})
    return {"corpus_sha256": corpus.sha256, "records": len(corpus.records),
            "boundary_cases": len(cases), "decision_counts": counts,
            "unambiguous": not conflicts, "ambiguous_cases": conflicts}
