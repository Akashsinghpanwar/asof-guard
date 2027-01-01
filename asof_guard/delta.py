"""Evaluator-side changed-manifest regression planning."""
from __future__ import annotations

from typing import Any

from .core import Corpus, ContractError, canonical, _boundary_queries_for
from .plan import make_query_plan


def plan_changes(previous: Corpus, current: Corpus, *,
                 limit: int = 10000) -> dict[str, Any]:
    """Build query-only coverage for facts changed between trusted snapshots.

    For every changed fact, combine all effective and knowledge boundary
    neighbours from BOTH snapshots, including removed revisions. The
    resulting plan is bound to the current corpus. No decisions or values
    are emitted. It is a targeted test plan, not proof of unchanged
    application behaviour outside the selected facts.
    """
    if type(previous) is not Corpus or type(current) is not Corpus:
        raise ContractError("expected two trusted Corpus snapshots")
    if type(limit) is not int or limit < 1:
        raise ContractError("limit must be a positive integer")
    added, removed, modified, groups = _changed_groups(previous, current)
    queries = [q.as_dict() for q in _boundary_queries_for(groups, limit=limit)]
    plan = make_query_plan(current, queries, limit=limit) if queries else None
    return {"previous_corpus_sha256": previous.sha256, "current_corpus_sha256": current.sha256,
            "added_source_ids": added, "removed_source_ids": removed,
            "modified_source_ids": modified, "changed_facts": sorted(groups),
            "query_count": len(queries), "query_plan": plan}


def _changed_groups(previous: Corpus, current: Corpus):
    """Shared union of changed-fact records; never materialize query cases."""
    if type(previous) is not Corpus or type(current) is not Corpus:
        raise ContractError("expected two trusted Corpus snapshots")
    old, new = previous.by_id, current.by_id
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    modified = sorted(source_id for source_id in old.keys() & new.keys()
                      if canonical(old[source_id].as_dict()) != canonical(new[source_id].as_dict()))
    facts = {new[source_id].fact for source_id in added + modified}
    facts.update(old[source_id].fact for source_id in removed + modified)
    # Do not construct a merged Corpus: a changed ID legitimately exists
    # in both snapshots with different intervals or values.
    groups = {fact: [] for fact in facts}
    for corpus in (previous, current):
        for row in corpus.records:
            if row.fact in groups:
                groups[row.fact].append(row)
    return added, removed, modified, groups
