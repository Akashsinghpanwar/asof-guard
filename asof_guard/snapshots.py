"""Build a trusted two-clock manifest from complete dated snapshots."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from .core import Corpus, ContractError, Record, canonical, day, fields


def import_snapshots(snapshots: list[dict[str, Any]]) -> Corpus:
    """Reconstruct half-open knowledge intervals from complete snapshots.

    Each snapshot has a strictly increasing known_on calendar day and a
    complete records array (possibly empty). Rows have explicit source_id,
    fact, value and effective_from, plus optional effective_to. A stable ID
    must denote the same immutable normalized record and occur in one
    contiguous run of snapshots. Omission retires it on that snapshot day.
    Later reappearance requires a new version ID.

    Dates, completeness and source provenance are caller-supplied trusted
    inputs. Do not use incremental updates, partial exports, timestamps
    rounded without an explicit policy or unverified historical availability.
    Before the first snapshot there is no evidence; the final snapshot is
    open-ended until a new trusted snapshot closes it.
    """
    if not isinstance(snapshots, list) or not snapshots:
        raise ContractError("expected a nonempty array of complete snapshots")
    previous = None
    seen: dict[str, Record] = {}
    active: dict[str, Record] = {}
    for index, snapshot in enumerate(snapshots, 1):
        try:
            fields(snapshot, {"known_on", "records"})
            known = day(snapshot["known_on"])
            if previous is not None and known <= previous:
                raise ContractError("snapshot dates must be strictly increasing")
            previous = known
            if not isinstance(snapshot["records"], list):
                raise ContractError("records must be a complete array")
            current: dict[str, Record] = {}
            for raw in snapshot["records"]:
                fields(raw, {"source_id", "fact", "value", "effective_from"}, {"effective_to"})
                new = Record.from_dict({**raw, "known_from": known.isoformat()})
                sid = new.source_id
                if sid in current:
                    raise ContractError("duplicate source_id in snapshot")
                if sid in active:
                    old = active[sid]
                    # Compare normalized typed content, not Python's equality
                    # (True == 1, 1 == 1.0). Keep the original known_from.
                    if canonical(new.as_dict()) != canonical(replace(old, known_from=known).as_dict()):
                        raise ContractError("source_id changed content; use a new version ID")
                    current[sid] = old
                elif sid in seen:
                    raise ContractError("retired source_id reappeared; use a new version ID")
                else:
                    current[sid] = new
            for sid, record in active.items():
                if sid not in current:
                    seen[sid] = replace(record, known_to=known)
            active = current
        except (ValueError, UnicodeError) as exc:
            raise ContractError(f"snapshot {index}: {exc}") from exc
    if not seen and not active:
        raise ContractError("snapshots contain no evidence records")
    return Corpus([*seen.values(), *active.values()])
