"""Audit whether a trusted version-manifest update rewrites frozen history."""
from __future__ import annotations

from typing import Any

from .core import Corpus, ContractError, Query, canonical, day
from .delta import plan_changes


def audit_history(previous: Corpus, current: Corpus, *, known_through: str,
                  limit: int = 10000) -> dict[str, Any]:
    """Compare reference decisions through an explicit inclusive knowledge cutoff.

    Only changed facts are tested, over union boundary neighbours plus the
    exact cutoff for each effective-date boundary. This is a manifest audit,
    not an observed agent evaluation. A changed past decision is flagged for
    review even if the change is an intentional correction to a bad manifest.
    """
    cutoff = day(known_through)
    delta = plan_changes(previous, current, limit=limit)
    plan = delta["query_plan"]
    selected = {}
    if plan is not None:
        for case in plan["cases"]:
            q = Query.from_dict(case["query"])
            if q.known_on <= cutoff:
                selected[q.case_id] = q
            at_cutoff = Query(q.fact, q.effective_on, cutoff)
            selected[at_cutoff.case_id] = at_cutoff
            if len(selected) > limit:
                raise ContractError(f"history query count exceeds limit {limit}")
    changes = []
    for q in sorted(selected.values(), key=lambda q: (q.fact, q.effective_on, q.known_on)):
        old = previous.decide(q).as_dict()
        new = current.decide(q).as_dict()
        fields = [key for key in ("status", "value", "source_ids", "reason")
                  if canonical(old[key]) != canonical(new[key])]
        if fields:
            changes.append({"case_id": q.case_id, "query": q.as_dict(),
                            "changed_fields": fields, "previous": old, "current": new})
    return {"previous_corpus_sha256": previous.sha256, "current_corpus_sha256": current.sha256,
            "known_through": cutoff.isoformat(), "changed_facts": delta["changed_facts"],
            "queries_checked": len(selected), "history_preserved": not changes,
            "unchanged_decisions": len(selected) - len(changes), "changed_decisions": len(changes),
            "changes": changes}
