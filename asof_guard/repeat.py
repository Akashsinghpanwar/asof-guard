"""Strict repeat-trial grading for independently captured application runs."""
from __future__ import annotations

from typing import Any

from .core import Corpus, ContractError
from .plan import _planned_cases
from .suite import grade_suite
from .identity import capture_id_from


def grade_repeated_suites(corpus: Corpus, trials: list[dict[str, Any]], *,
                          expected_trials: int, limit: int = 10000,
                          max_observations: int = 100000,
                          query_plan: dict[str, Any] | None = None,
                          require_capture_id: bool = False) -> dict[str, Any]:
    """Require exactly N complete trial captures on identical trusted queries.

    Each trial is independently graded; missing trials or incomplete
    coverage fail the gate. Per-query stability is reported only for an
    exactly complete matrix, never by averaging away missing runs. The
    caller, not the evaluator, must establish independent capture.
    Tagged captures must carry distinct IDs; strict mode also refuses legacy
    untagged trials. IDs guard accidental replay, not deliberate fabrication.
    """
    if type(expected_trials) is not int or expected_trials < 2:
        raise ContractError("expected_trials must be an integer of at least two")
    if type(max_observations) is not int or max_observations < 1:
        raise ContractError("max_observations must be a positive integer")
    if type(require_capture_id) is not bool:
        raise ContractError("require_capture_id must be boolean")
    if not isinstance(trials, list):
        raise ContractError("trials must be a list of captured suites")
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("repeat grading requires a nonempty query matrix")
    if len(cases) * max(expected_trials, len(trials)) > max_observations:
        raise ContractError("repeat matrix exceeds max_observations")
    actual_rows = 0
    seen_capture_ids: set[str] = set()
    for trial in trials:
        if not isinstance(trial, dict) or not isinstance(trial.get("observations"), list):
            raise ContractError("each trial must be a captured suite")
        capture_id = capture_id_from(trial)
        if capture_id is None and require_capture_id:
            raise ContractError("each trial requires an acquisition-time capture_id")
        if capture_id is not None:
            if capture_id in seen_capture_ids:
                raise ContractError("duplicate trial capture_id; use distinct acquisitions")
            seen_capture_ids.add(capture_id)
        actual_rows += len(trial["observations"])
        if actual_rows > max_observations:
            raise ContractError("repeat observations exceed max_observations")

    counts = {case["case_id"]: {"value_correct": 0, "evidence_correct": 0, "passed": 0,
                               "failed_trials": []} for case in cases}
    details = []
    totals = {"total": 0, "passed": 0, "value_correct": 0, "evidence_correct": 0}
    for number, data in enumerate(trials, 1):
        report = grade_suite(corpus, data, require_complete=True, limit=limit, query_plan=query_plan)
        details.append({"trial": number, "summary": report["summary"], "coverage": report["coverage"]})
        for key in totals:
            totals[key] += report["summary"][key]
        for result in report["results"]:
            entry = counts.get(result["case_id"])
            if entry is None:
                continue
            entry["value_correct"] += result["value_ok"]
            entry["evidence_correct"] += result["evidence_ok"]
            entry["passed"] += result["passed"]
            if not result["passed"]:
                entry["failed_trials"].append(number)
    complete = len(trials) == expected_trials and all(row["coverage"]["complete"] for row in details)
    stable = None
    per_case = None
    if complete:
        per_case = [{**case, **counts[case["case_id"]]} for case in cases]
        stable = {
            "always_passed": sum(r["passed"] == expected_trials for r in per_case),
            "never_passed": sum(r["passed"] == 0 for r in per_case),
            "intermittent_full": sum(0 < r["passed"] < expected_trials for r in per_case),
            "intermittent_value": sum(0 < r["value_correct"] < expected_trials for r in per_case),
            "intermittent_evidence": sum(0 < r["evidence_correct"] < expected_trials for r in per_case),
        }
    return {"corpus_sha256": corpus.sha256, "expected_trials": expected_trials,
            "observed_trials": len(trials),
            "tagged_trials": len(seen_capture_ids), "require_capture_id": require_capture_id,
            "expected_cases_per_trial": len(cases),
            "expected_observations": len(cases) * expected_trials, "coverage_complete": complete,
            "all_passed": complete and totals["passed"] == totals["total"],
            "summary": totals, "trial_results": details, "stability": stable, "cases": per_case}
