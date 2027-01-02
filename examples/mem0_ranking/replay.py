"""Offline replay using Mem0's actual hybrid ranker, with planted scores."""
import json
import os
import tempfile
import uuid

from asof_guard import Corpus, capture_context_suite, grade_context_suite, make_query_plan

# Independently authored expected source manifest (not derived from retrieval).
REFERENCE = [
    dict(source_id="sla-original", fact="reply_hours", value=24,
         effective_from="2026-01-01", effective_to="2026-02-01",
         known_from="2026-01-01"),
    dict(source_id="sla-upgrade", fact="reply_hours", value=4,
         effective_from="2026-02-01", known_from="2026-02-10",
         known_to="2026-03-01"),
    dict(source_id="sla-confirmed", fact="reply_hours", value=4,
         effective_from="2026-02-01", known_from="2026-03-01"),
]

# Application-owned metadata. Scores are deliberately chosen, not embeddings.
CANDIDATES = [
    dict(id="sla-original", score=0.96, payload=dict(
        value=24, active="2026-01-01", expires="2026-02-01",
        recorded="2026-01-01", superseded=None)),
    dict(id="sla-upgrade", score=0.72, payload=dict(
        value=4, active="2026-02-01", expires=None,
        recorded="2026-02-10", superseded="2026-03-01")),
    dict(id="sla-confirmed", score=0.85, payload=dict(
        value=4, active="2026-02-01", expires=None,
        recorded="2026-03-01", superseded=None)),
]
# Expected outputs authored at boundaries, including the no-evidence gap.
CASES = [
    ("01-15", "01-15", "sla-original", 24),
    ("01-15", "03-10", "sla-original", 24),
    ("02-01", "02-01", None, None),
    ("02-09", "02-09", None, None),
    ("02-10", "02-10", "sla-upgrade", 4),
    ("02-20", "02-28", "sla-upgrade", 4),
    ("02-20", "03-01", "sla-confirmed", 4),
    ("03-10", "03-10", "sla-confirmed", 4),
]
MODES = ("relevance", "latest", "filter-after-top1", "filter-before-top1")


def eligible(row, query):
    p = row["payload"]
    effective, known = query["effective_on"], query["known_on"]
    return (p["active"] <= effective
            and (p["expires"] is None or effective < p["expires"])
            and p["recorded"] <= known
            and (p["superseded"] is None or known < p["superseded"]))


def capture(query, mode, ranker):
    if mode not in MODES:
        raise ValueError("unknown ranking mode")
    rows = CANDIDATES
    if mode == "filter-before-top1":
        rows = [row for row in rows if eligible(row, query)]
    if mode == "latest":
        cards = sorted(rows, key=lambda row: row["payload"]["recorded"],
                       reverse=True)[:1]
    else:
        cards = ranker(rows, {}, {}, threshold=0.1, top_k=1)
    if mode == "filter-after-top1":
        cards = [row for row in cards if eligible(row, query)]

    # Actual hypothetical prompt boundary: serialize retrieval output first.
    # The scripted reader is not an LLM; capture IDs from all rendered cards.
    rendered = json.dumps(cards, allow_nan=False)
    actual = json.loads(rendered)
    picked = actual[0] if actual else None
    answer = (dict(status="answer", value=picked["payload"]["value"],
                   source_ids=[picked["id"]])
              if picked else dict(status="abstain", source_ids=[]))
    return dict(response=answer, context_source_ids=[row["id"] for row in actual])


def replay(ranker):
    corpus = Corpus.from_json(REFERENCE)
    queries = [dict(fact="reply_hours", effective_on="2026-" + effective,
                    known_on="2026-" + known) for effective, known, _, _ in CASES]
    plan = make_query_plan(corpus, queries)
    result = {}
    for mode in MODES:
        observations, contexts = capture_context_suite(
            corpus, lambda q: capture(q, mode, ranker), query_plan=plan,
            capture_id=uuid.uuid4().hex)
        report = grade_context_suite(
            corpus, observations, contexts, query_plan=plan,
            require_eligible_fact_context=True, require_capture_id=True)
        result[mode] = report
    return result


def main():
    # Disable package telemetry before import; do not create Memory or a client.
    os.environ["MEM0_TELEMETRY"] = "False"
    with tempfile.TemporaryDirectory(prefix="asof-mem0-") as directory:
        os.environ["MEM0_DIR"] = directory
        from mem0.utils.scoring import score_and_rank
        for mode, report in replay(score_and_rank).items():
            print(mode, json.dumps(report["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
