"""Copyable strict pytest gate with fixed scripted answers, not a model benchmark."""
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest

from asof_guard import (Corpus, capture_context_suite, context_markdown_summary,
                        grade_context_suite)
from asof_guard.demo import retrieve


@pytest.mark.parametrize("fixture", ["corpus.json", "pep719/corpus.json"],
                         ids=["refund-policy", "pep719-archive"])
def test_no_future_evidence_in_model_input(fixture):
    rows = json.loads((Path(__file__).resolve().parents[1] / fixture).read_text(encoding="utf-8"))
    corpus = Corpus.from_json(rows)
    mode = os.environ.get("ASOF_CONTEXT_MODE", "known")
    assert mode in ("known", "future"), "unknown context mode"

    def respond(query):
        # Simulated broad retrieval may include historical background, but
        # must exclude records unavailable at the requested knowledge date.
        cards = [{"source_id": row["source_id"], "value": row["value"]}
                 for row in rows if row["fact"] == query["fact"]
                 and (mode == "future" or row["known_from"] <= query["known_on"])]
        rendered_input = json.dumps({"query": query, "evidence": cards})
        # At the actual input boundary, independently record every visible ID.
        visible_ids = [card["source_id"] for card in json.loads(rendered_input)["evidence"]]
        # Fixed scripted output isolates the effect of context contamination.
        # In production, invoke your real application and capture both paths.
        answer = retrieve(rows, query, point_in_time=True)
        return {"response": answer, "context_source_ids": visible_ids}

    observations, contexts = capture_context_suite(
        corpus, respond, capture_id=uuid4().hex, limit=200)
    report = grade_context_suite(corpus, observations, contexts, limit=200,
                                 require_known_context=True, require_capture_id=True)
    if not report["all_passed"]:
        pytest.fail(context_markdown_summary(report), pytrace=False)
