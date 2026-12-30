"""Equal Ragas retrieval scores can hide a strict knowledge-date regression."""
import asyncio
import json
import os
from uuid import uuid4

from asof_guard import Corpus, capture_context_suite, compare_context_suites, make_query_plan


async def replay():
    # Use only direct ID-based metrics, no LLM/embedding providers or tracing.
    os.environ["RAGAS_DO_NOT_TRACK"] = "true"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    os.environ["LANGSMITH_TRACING"] = "false"
    from ragas import SingleTurnSample
    from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall

    rows = [
        dict(source_id="may-03", fact="refund_days", value=30,
             effective_from="2026-01-01", known_from="2026-05-03", known_to="2026-06-03"),
        dict(source_id="june-03", fact="refund_days", value=30,
             effective_from="2026-01-01", known_from="2026-06-03", known_to="2026-06-25"),
        dict(source_id="june-25", fact="refund_days", value=30,
             effective_from="2026-01-01", known_from="2026-06-25"),
    ]
    corpus = Corpus.from_json(rows)
    query = dict(fact="refund_days", effective_on="2026-06-20", known_on="2026-06-20")
    plan = make_query_plan(corpus, [query])
    metrics = {}
    captures = {}
    for label, selected in (
        ("earlier_background", ["june-03", "may-03"]),
        ("future_background", ["june-03", "june-25"]),
    ):
        # Independently capture IDs from the serialized model-facing cards.
        model_input = json.dumps([{"source_id": row["source_id"], "value": row["value"]}
                                  for sid in selected for row in rows if row["source_id"] == sid])
        ids = [card["source_id"] for card in json.loads(model_input)]
        reference_ids = ["june-03"]  # same independent gold ID in both conditions
        sample = SingleTurnSample(retrieved_context_ids=ids, reference_context_ids=reference_ids)
        metrics[label] = {
            "id_precision": await IDBasedContextPrecision().single_turn_ascore(sample),
            "id_recall": await IDBasedContextRecall().single_turn_ascore(sample),
        }
        # Fixed scripted answer, not an LLM behavior measurement.
        captures[label] = capture_context_suite(
            corpus, lambda _: {"response": {"status": "answer", "value": 30,
                                            "source_ids": ["june-03"]},
                               "context_source_ids": ids},
            query_plan=plan, capture_id=uuid4().hex)
    paired = compare_context_suites(
        corpus, *captures["earlier_background"], *captures["future_background"],
        query_plan=plan, require_known_context=True, require_capture_id=True)
    return {"retrieval": metrics, "baseline": paired["baseline"]["summary"],
            "candidate": paired["candidate"]["summary"],
            "knowledge_transitions": paired["transitions"]["knowledge"],
            "no_regressions": paired["no_regressions"]}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(replay()), indent=2))
