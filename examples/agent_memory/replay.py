"""Replay synthetic agent memory updates recorded after their effective date."""
import json
import uuid

from asof_guard import Corpus, capture_context_suite, grade_context_suite, make_query_plan

# Trusted scenario, authored independently of the candidate event retrieval.
ORACLE = [
    dict(source_id="policy-old", fact="workspace_plan", value="Basic",
         effective_from="2026-01-01", effective_to="2026-02-01", known_from="2026-01-01"),
    dict(source_id="policy-new", fact="workspace_plan", value="Pro",
         effective_from="2026-02-01", known_from="2026-02-10", known_to="2026-03-01"),
    dict(source_id="policy-corrected", fact="workspace_plan", value="Pro",
         effective_from="2026-02-01", known_from="2026-03-01"),
]
# Synthetic application journal, in recorded-event order. The old plan has a
# known expiry. A retrospective upgrade is recorded later, not on Feb 1.
EVENTS = [
    dict(id="policy-old", value="Basic", active="2026-01-01", expires="2026-02-01",
         recorded="2026-01-01"),
    dict(id="policy-new", value="Pro", active="2026-02-01", expires=None,
         recorded="2026-02-10"),
    dict(id="policy-corrected", value="Pro", active="2026-02-01", expires=None,
         recorded="2026-03-01"),
]
# Explicit boundary expectations: status/value and exact immutable event ID.
CASES = [
    ("01-15", "01-15", "Basic", "policy-old"),
    ("01-15", "03-01", "Basic", "policy-old"),
    ("02-01", "02-01", None, None),
    ("02-09", "02-09", None, None),
    ("02-10", "02-10", "Pro", "policy-new"),
    ("02-20", "02-20", "Pro", "policy-new"),
    ("02-20", "03-01", "Pro", "policy-corrected"),
    ("03-02", "03-02", "Pro", "policy-corrected"),
]
MODES = ("two-clock", "latest-only", "effective-only", "known-history", "future-context")


def response(query, mode):
    if mode not in MODES:
        raise ValueError("invalid replay mode")
    eligible = EVENTS
    if mode != "latest-only":
        when = query["effective_on"]
        eligible = [e for e in eligible if e["active"] <= when
                    and (e["expires"] is None or when < e["expires"])]
    if mode in ("two-clock", "known-history", "future-context"):
        eligible = [e for e in eligible if e["recorded"] <= query["known_on"]]
    # Latest recorded event wins within the selected effective interval.
    chosen = eligible[-1] if eligible else None
    if mode == "future-context":
        cards = EVENTS
    elif mode == "known-history":
        cards = [e for e in EVENTS if e["recorded"] <= query["known_on"]]
    else:
        cards = [chosen] if chosen else []
    # Capture the full serialized application input, rather than inferring
    # its contents from the citations. No real AI model is called.
    rendered = json.dumps(cards)
    captured_ids = [card["id"] for card in json.loads(rendered)]
    answer = (dict(status="answer", value=chosen["value"], source_ids=[chosen["id"]])
              if chosen else dict(status="abstain", source_ids=[]))
    return dict(response=answer, context_source_ids=captured_ids)


def replay(*, eligible_fact_context=False):
    # Keep the default compatible with the published v0.5.0 package.
    # The opt-in stronger policy requires current development code.
    corpus = Corpus.from_json(ORACLE)
    queries = [dict(fact="workspace_plan", effective_on="2026-" + effective,
                    known_on="2026-" + known) for effective, known, _, _ in CASES]
    plan = make_query_plan(corpus, queries)
    out = {}
    for mode in MODES:
        obs, ctx = capture_context_suite(corpus, lambda q: response(q, mode),
                                         query_plan=plan, capture_id=uuid.uuid4().hex)
        report = grade_context_suite(corpus, obs, ctx, query_plan=plan,
                                     require_known_context=True, require_capture_id=True,
                                     **({"require_eligible_fact_context": True} if eligible_fact_context else {}))
        out[mode] = dict(summary=report["summary"], cases=report["results"])
    return out


def main():
    print(json.dumps(replay(), indent=2))


if __name__ == "__main__":
    main()
