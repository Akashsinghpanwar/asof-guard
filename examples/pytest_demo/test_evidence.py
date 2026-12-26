"""Run a complete evidence regression as one pytest test.

This example uses the offline synthetic retrieval callback. Replace it with
your own read-only application path and an independent trusted manifest.
"""
import json
import os
from pathlib import Path

import pytest

from asof_guard import Corpus, capture_suite, grade_suite, markdown_summary
from examples.retrieval_demo import retrieve


def test_complete_evidence_boundary_suite():
    rows = json.loads((Path(__file__).resolve().parents[1] / "corpus.json").read_text(encoding="utf-8"))
    corpus = Corpus.from_json(rows)
    mode = os.environ.get("ASOF_DEMO_MODE", "as-of")
    assert mode in ("effective-only", "as-of"), "unknown demo mode"
    # Application callback receives only the actual query, not expected output.
    observations = capture_suite(
        corpus, lambda query: retrieve(rows, query, point_in_time=mode == "as-of"), limit=100
    )
    report = grade_suite(corpus, observations, require_complete=True, limit=100)
    if not report["coverage"]["complete"] or report["summary"]["passed"] != report["summary"]["total"]:
        pytest.fail(markdown_summary(report), pytrace=False)
