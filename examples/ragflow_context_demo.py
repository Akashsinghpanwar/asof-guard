"""Offline RAGFlow retrieve-chunks response-shape replay; no server/model calls."""
import argparse
from hashlib import sha256
import json
from uuid import uuid4

from asof_guard import (Corpus, ContractError, capture_context_suite,
                        grade_context_suite, make_query_plan)

# Fictional single-fact editions, independently reviewed for the exercise.
# A correction keeps the number; no historical text or proprietary data.
ROWS = [
    {"source_id": "refund-original", "fact": "refund", "value": 30,
     "effective_from": "2026-01-01", "known_from": "2026-01-01", "known_to": "2026-02-01"},
    {"source_id": "refund-corrected", "fact": "refund", "value": 30,
     "effective_from": "2026-01-01", "known_from": "2026-02-01"},
    {"source_id": "support-new", "fact": "support", "value": 7,
     "effective_from": "2026-03-01", "known_from": "2026-03-01"},
]
QUERIES = [
    {"fact": "refund", "effective_on": "2026-01-15", "known_on": "2026-01-15"},
    {"fact": "refund", "effective_on": "2026-01-15", "known_on": "2026-02-15"},
    {"fact": "refund", "effective_on": "2025-12-31", "known_on": "2026-01-15"},
    {"fact": "support", "effective_on": "2026-03-01", "known_on": "2026-02-15"},
]


def _id(value):
    if type(value) is not str or not value or value.strip() != value:
        raise ContractError("invalid chunk identity")
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ContractError("invalid chunk identity") from None
    return value


def pack_chunks(payload, registry):
    """Pack a documented response envelope using a trusted chunk registry.

    Registry keys are (dataset_id, document_id, chunk_id); values are
    (immutable fact-version source_id, SHA-256 of the exact UTF-8 content).
    Only use independently reviewed identities/content from ingestion.
    Does not use returned metadata or document timestamps to infer dates.
    Call AFTER choosing the actual model-facing subset. Here every returned
    chunk is packed. All chunks remain in order; only source IDs deduplicate.
    """
    if type(payload) is not dict or type(payload.get("code")) is not int or payload["code"] != 0:
        raise ContractError("retrieval did not return success")
    data = payload.get("data")
    if type(data) is not dict or type(data.get("chunks")) is not list:
        raise ContractError("missing retrieval chunks array")
    seen = set()
    cards = []
    for chunk in data["chunks"]:
        if type(chunk) is not dict:
            raise ContractError("invalid retrieval chunk")
        key = tuple(_id(chunk.get(field)) for field in ("dataset_id", "document_id", "id"))
        if key in seen:
            raise ContractError("duplicate retrieval chunk")
        seen.add(key)
        if key not in registry or type(chunk.get("content")) is not str:
            raise ContractError("unregistered or malformed retrieval chunk")
        source_id, expected_hash = registry[key]
        try:
            digest = sha256(chunk["content"].encode("utf-8")).hexdigest()
        except UnicodeError:
            raise ContractError("invalid retrieval content") from None
        if digest != expected_hash:
            raise ContractError("retrieval content differs from reviewed chunk")
        cards.append({"source_id": _id(source_id), "content": chunk["content"]})
    return json.dumps(cards, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def context_ids(packed):
    """Capture IDs from the exact serialized cards supplied to the model."""
    return list(dict.fromkeys(card["source_id"] for card in json.loads(packed)))


def fixture():
    chunks, registry = {}, {}
    for row in ROWS:
        sid = row["source_id"]
        # Separate version documents and synthetic chunk IDs, not URLs.
        key = ("fictional-dataset", "doc-" + sid, "chunk-" + sid)
        content = json.dumps(row, sort_keys=True)
        chunks[sid] = dict(zip(("dataset_id", "document_id", "id"), key),
                           content=content)
        registry[key] = (sid, sha256(content.encode("utf-8")).hexdigest())
    return chunks, registry


def _eligible(row, q):
    # Independent application filtering for the synthetic scenario.
    return (row["fact"] == q["fact"] and row["effective_from"] <= q["effective_on"]
            and row["known_from"] <= q["known_on"]
            and ("effective_to" not in row or q["effective_on"] < row["effective_to"])
            and ("known_to" not in row or q["known_on"] < row["known_to"]))


def _retrieve(chunks, query, mode):
    selected = [row["source_id"] for row in ROWS if _eligible(row, query)]
    # Deliberate simulated retrieval faults, not a live RAGFlow reproduction.
    if mode == "faulty":
        if query == QUERIES[0]:
            selected.append("refund-corrected")  # uncited future revision
        elif query == QUERIES[1]:
            selected.append("refund-original")  # known but obsolete
        elif query == QUERIES[3]:
            selected.append("support-new")  # nonempty fallback on no match
    results = [chunks[sid] for sid in selected]
    return {"code": 0, "data": {"chunks": results, "total": len(results)}}


def _answer_script(query, packed):
    # Scripted, not an LLM; reads only visible synthetic cards and dates.
    eligible = {}
    for card in json.loads(packed):
        row = json.loads(card["content"])
        if _eligible(row, query):
            eligible[card["source_id"]] = row["value"]
    if len(eligible) != 1:
        return {"status": "abstain", "source_ids": []}
    sid, value = next(iter(eligible.items()))
    return {"status": "answer", "value": value, "source_ids": [sid]}


def replay(mode):
    if mode not in ("clean", "faulty"):
        raise ContractError("invalid replay mode")
    corpus = Corpus.from_json(ROWS)
    plan = make_query_plan(corpus, QUERIES)
    chunks, registry = fixture()

    def respond(q):
        packed = pack_chunks(_retrieve(chunks, q, mode), registry)
        return {"response": _answer_script(q, packed),
                "context_source_ids": context_ids(packed)}

    obs, ctx = capture_context_suite(corpus, respond, query_plan=plan, capture_id=uuid4().hex)
    reports = {}
    for name, flags in [
        ("membership", {}),
        ("knowledge", {"require_known_context": True}),
        ("eligible", {"require_eligible_fact_context": True}),
    ]:
        reports[name] = grade_context_suite(corpus, obs, ctx, query_plan=plan,
                                            require_capture_id=True, **flags)
    return reports


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("clean", "faulty"), required=True)
    args = p.parse_args()
    reports = replay(args.mode)
    # Aggregate-only output: no retrieved strings/IDs/digests/dates.
    summary = {name: {"all_passed": report["all_passed"], **report["summary"]}
               for name, report in reports.items()}
    print(json.dumps(summary, indent=2))
    return 0 if reports["eligible"]["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
