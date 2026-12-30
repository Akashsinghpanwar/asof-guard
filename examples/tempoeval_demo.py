"""Complementary temporal retrieval metrics and point-in-time evidence checks."""
import json

from asof_guard import (Corpus, Query, capture_context_suite, grade,
                        grade_context_suite, make_query_plan)
from tempoeval.core import FocusTime
from tempoeval.metrics import TemporalPrecision, TemporalRecall


def replay():
    # Two original synthetic editions have the same answer and focus year.
    corpus = Corpus.from_json([
        dict(source_id="june-03", fact="refund_days", value=30,
             effective_from="2026-01-01", known_from="2026-06-03",
             known_to="2026-06-25"),
        dict(source_id="june-25", fact="refund_days", value=30,
             effective_from="2026-01-01", known_from="2026-06-25"),
    ])
    raw_query = dict(fact="refund_days", effective_on="2026-06-20",
                     known_on="2026-06-20")
    query = Query.from_dict(raw_query)
    plan = make_query_plan(corpus, [raw_query])
    result = {}
    for label, cited, visible in (
        ("eligible", "june-03", ["june-03"]),
        ("wrong_edition", "june-25", ["june-25"]),
        ("uncited_future", "june-03", ["june-03", "june-25"]),
    ):
        # Explicit focus-year labels and independently curated gold source ID.
        precision = TemporalPrecision(use_focus_time=True).compute(
            qft=FocusTime.from_years([2026]),
            dfts=[FocusTime.from_years([2026]) for _ in visible],
            k=len(visible))
        recall = TemporalRecall().compute(retrieved_ids=visible,
                                          gold_ids=["june-03"], k=len(visible))
        answer = dict(status="answer", value=30, source_ids=[cited])
        ordinary = grade(corpus, query, answer)
        # Simulate the exact model input boundary, with independent ID capture.
        serialized = json.dumps([{"source_id": sid, "value": 30} for sid in visible])
        model_ids = [card["source_id"] for card in json.loads(serialized)]
        observations, contexts = capture_context_suite(
            corpus, lambda _: {"response": answer, "context_source_ids": model_ids},
            query_plan=plan)
        strict = grade_context_suite(corpus, observations, contexts,
                                     query_plan=plan, require_known_context=True)
        result[label] = {"focus_year_precision": precision, "gold_id_recall": recall,
                         "value_correct": ordinary["value_ok"],
                         "eligible_citation": ordinary["evidence_ok"],
                         "strict_context_pass": strict["all_passed"]}
    return result


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
