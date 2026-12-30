"""One document edition, multiple facts: preserve the actual claim citation."""
import json
import uuid

from asof_guard import Corpus, capture_context_suite, grade_context_suite, make_query_plan

# In a real app, freeze an independently reviewed manifest of fact-version IDs.
# The document editions happen to state the same value for both distinct facts.
REFERENCE = [
    {"source_id": "returns-v1/refund_days", "fact": "refund_days", "value": 30,
     "effective_from": "2026-01-01", "known_from": "2026-01-05", "known_to": "2026-03-15"},
    {"source_id": "returns-v1/exchange_days", "fact": "exchange_days", "value": 30,
     "effective_from": "2026-01-01", "known_from": "2026-01-05", "known_to": "2026-03-15"},
    {"source_id": "returns-v2/refund_days", "fact": "refund_days", "value": 30,
     "effective_from": "2026-01-01", "known_from": "2026-03-15"},
    {"source_id": "returns-v2/exchange_days", "fact": "exchange_days", "value": 30,
     "effective_from": "2026-01-01", "known_from": "2026-03-15"},
]

# Separate synthetic retrieval store. IDs are assigned to evidence cards at
# ingestion, not constructed from a model's document-only citation or query.
CARDS = [
    {"document_edition": "returns-v1", "source_id": "returns-v1/refund_days",
     "fact": "refund_days", "value": 30},
    {"document_edition": "returns-v1", "source_id": "returns-v1/exchange_days",
     "fact": "exchange_days", "value": 30},
    {"document_edition": "returns-v2", "source_id": "returns-v2/refund_days",
     "fact": "refund_days", "value": 30},
    {"document_edition": "returns-v2", "source_id": "returns-v2/exchange_days",
     "fact": "exchange_days", "value": 30},
]
QUERIES = [{"fact": fact, "effective_on": "2026-02-10", "known_on": known}
           for known in ("2026-03-14", "2026-03-15")
           for fact in ("refund_days", "exchange_days")]
MODES = ("clean", "wrong-fact", "document-only", "future-sibling", "missing-card")


def retrieve(query):
    # An independent, tiny simulated index of available document editions.
    edition = "returns-v1" if query["known_on"] < "2026-03-15" else "returns-v2"
    return [dict(card) for card in CARDS if card["document_edition"] == edition]


def scripted_answer(query, visible, mode):
    # A deterministic stand-in for the model. No reference decision is used.
    card = next(card for card in visible if card["fact"] == query["fact"])
    if mode == "wrong-fact":
        card = next(other for other in visible if other["fact"] != query["fact"])
    citation = card["document_edition"] if mode == "document-only" else card["source_id"]
    return {"status": "answer", "value": card["value"], "source_ids": [citation]}


def call_application(query, mode):
    if mode not in MODES:
        raise ValueError("unknown counterfactual")
    cards = retrieve(query)
    # Intentionally hold the answer fixed under planted context contamination
    # or missing-card conditions. This is not a real model inference.
    answer = scripted_answer(query, json.loads(json.dumps(cards)), mode)
    if mode == "future-sibling" and query["known_on"] < "2026-03-15":
        cards.extend(card for card in CARDS
                     if card["document_edition"] == "returns-v2" and card["fact"] != query["fact"])
    if mode == "missing-card":
        cards = [card for card in cards if card["fact"] != query["fact"]]
    serialized = json.dumps(cards, separators=(",", ":"), ensure_ascii=False)
    # Actual model-input boundary: parse the serialized evidence independently
    # of the returned citations. Never expand an edition-level citation to a
    # guessed fact ID, or copy the returned citation into this list.
    visible_ids = list(dict.fromkeys(card["source_id"] for card in json.loads(serialized)))
    return {"response": answer, "context_source_ids": visible_ids}


def run():
    corpus = Corpus.from_json(REFERENCE)
    plan = make_query_plan(corpus, QUERIES)
    results = {}
    for mode in MODES:
        observations, contexts = capture_context_suite(
            corpus, lambda query: call_application(query, mode), query_plan=plan,
            capture_id=uuid.uuid4().hex)
        report = grade_context_suite(corpus, observations, contexts, query_plan=plan,
                                     require_capture_id=True, require_known_context=True)
        results[mode] = {"summary": report["summary"],
                         "issues": sorted({issue for row in report["results"] for issue in row["issues"]}),
                         "coverage": report["observation_coverage"]["complete"]
                         and report["context_coverage"]["complete"]}
    return results


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
