"""Synthetic source identity replay: same logical document, changed bytes,
and a rollback to the original bytes. No external I/O or model.

Run: python -m examples.snapshot_identity_demo
"""
import hashlib
import json

from asof_guard import ContractError, Query, grade, import_snapshots

# A trusted complete snapshot observation is the knowledge clock in this
# example. The effective date is independently known from the policy.
# The fact value and logical source path remain unchanged.
ORIGINAL = b"Effective 2026-01-01. Refund period: 30 days. Submit by email."
EDITED = b"Effective 2026-01-01. Refund period: 30 days. Submit using the portal."
OBSERVATIONS = (
    ("2026-01-05", ORIGINAL), ("2026-02-01", ORIGINAL),
    ("2026-03-15", EDITED), ("2026-03-20", EDITED),
    ("2026-04-01", ORIGINAL), ("2026-04-10", None),
)


def availability_id(content, first_seen):
    # For this one-document, one-fact example only. Real ingestion also
    # needs a stable logical source/fact identity and extraction contract.
    return "refund-policy:" + hashlib.sha256(content).hexdigest() + ":" + first_seen


def snapshots(mode):
    """Build full snapshot manifests for three illustrative ID schemes."""
    if mode not in {"logical", "hash", "availability"}:
        raise ValueError("unknown ID scheme")
    previous_digest = None
    first_seen = None
    result = []
    for day, content in OBSERVATIONS:
        records = []
        if content is None:
            previous_digest = first_seen = None
        else:
            digest = hashlib.sha256(content).hexdigest()
            if digest != previous_digest:
                previous_digest, first_seen = digest, day
            if mode == "logical":
                source_id = "refund-policy"
            elif mode == "hash":
                source_id = "refund-policy:" + digest
            else:
                source_id = availability_id(content, first_seen)
            records.append({"source_id": source_id, "fact": "refund_days",
                            "value": 30, "effective_from": "2026-01-01"})
        result.append({"known_on": day, "records": records})
    return result


def replay():
    # Independently specified expected edition at each point, not generated
    # by the library's decide() method.
    cases = (
        ("2026-01-04", None), ("2026-01-05", "first"),
        ("2026-02-01", "first"), ("2026-03-14", "first"),
        ("2026-03-15", "edit"), ("2026-03-20", "edit"),
        ("2026-04-01", "rollback"), ("2026-04-09", "rollback"),
        ("2026-04-10", None),
    )
    ids = {
        "first": availability_id(ORIGINAL, "2026-01-05"),
        "edit": availability_id(EDITED, "2026-03-15"),
        "rollback": availability_id(ORIGINAL, "2026-04-01"),
    }
    good = import_snapshots(snapshots("availability"))
    logical = import_snapshots(snapshots("logical"))
    try:
        import_snapshots(snapshots("hash"))
    except ContractError as exc:
        hash_only_refused = "retired source_id reappeared" in str(exc)
    else:
        hash_only_refused = False
    scores = {name: {"value": 0, "strict": 0} for name in
              ("mutable_logical_id", "latest_availability_id", "correct_availability_id")}
    expected_editions_match = True
    for day, episode in cases:
        query = Query.from_dict({"fact": "refund_days", "effective_on": "2026-01-10",
                                 "known_on": day})
        expected = ids[episode] if episode else None
        expected_editions_match &= good.decide(query).source_ids == ((expected,) if expected else ())
        # The naive manifest has one unchanged scalar row; it cannot tell
        # whether different source bytes were observed or cited.
        for name, corpus, cited in (
            ("mutable_logical_id", logical, "refund-policy" if episode else None),
            ("latest_availability_id", good, ids["rollback"] if episode else None),
            ("correct_availability_id", good, expected),
        ):
            response = ({"status": "answer", "value": 30, "source_ids": [cited]}
                        if cited else {"status": "abstain", "source_ids": []})
            result = grade(corpus, query, response)
            scores[name]["value"] += result["value_ok"]
            scores[name]["strict"] += result["passed"]
    absent_refused = []
    for field in ("known_on", "effective_from"):
        malformed = snapshots("availability")
        if field == "known_on":
            del malformed[0][field]
        else:
            del malformed[0]["records"][0][field]
        try:
            import_snapshots(malformed)
        except ContractError:
            absent_refused.append(field)
    return {"cases": len(cases), "scores": scores,
            "expected_editions_match": bool(expected_editions_match),
            "logical_record_count": len(logical.by_id),
            "availability_record_count": len(good.by_id),
            "hash_only_rollback_refused": hash_only_refused,
            "missing_dates_refused": absent_refused}


if __name__ == "__main__":
    result = replay()
    print(json.dumps(result, indent=2))
    expected = {"mutable_logical_id": {"value": 9, "strict": 9},
                "latest_availability_id": {"value": 9, "strict": 4},
                "correct_availability_id": {"value": 9, "strict": 9}}
    if not (result["scores"] == expected and result["expected_editions_match"]
            and result["hash_only_rollback_refused"]
            and result["missing_dates_refused"] == ["known_on", "effective_from"]
            and result["logical_record_count"] == 1 and result["availability_record_count"] == 3):
        raise SystemExit(1)
