"""Audit whether a trusted version-manifest update rewrites frozen history."""
from __future__ import annotations

from typing import Any

from .core import Corpus, canonical, day, _boundary_queries_for
from .delta import _changed_groups


def audit_history(previous: Corpus, current: Corpus, *, known_through: str,
                  limit: int = 10000) -> dict[str, Any]:
    """Compare reference decisions through an explicit inclusive knowledge cutoff.

    Only changed facts are tested, over union boundary neighbours plus the
    exact cutoff for each effective-date boundary. This is a manifest audit,
    not an observed agent evaluation. A changed past decision is flagged for
    review even if the change is an intentional correction to a bad manifest.
    """
    cutoff = day(known_through)
    _, _, _, groups = _changed_groups(previous, current)
    # Use exactly the same effective boundaries and historical knowledge
    # neighbours as the full delta plan, including the cutoff, but do not
    # materialize/charge a Cartesian matrix of dates after the cutoff.
    changes = []
    checked = 0
    for q in _boundary_queries_for(groups, limit=limit, known_through=cutoff):
        checked += 1
        old = previous.decide(q).as_dict()
        new = current.decide(q).as_dict()
        fields = [key for key in ("status", "value", "source_ids", "reason")
                  if canonical(old[key]) != canonical(new[key])]
        if fields:
            changes.append({"case_id": q.case_id, "query": q.as_dict(),
                            "changed_fields": fields, "previous": old, "current": new})
    return {"previous_corpus_sha256": previous.sha256, "current_corpus_sha256": current.sha256,
            "known_through": cutoff.isoformat(), "changed_facts": sorted(groups),
            "queries_checked": checked, "history_preserved": not changes,
            "unchanged_decisions": checked - len(changes), "changed_decisions": len(changes),
            "changes": changes}
