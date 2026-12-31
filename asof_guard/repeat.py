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


def grade_repeated_context_suites(
    corpus: Corpus, trials: list[tuple[dict[str, Any], dict[str, Any]]], *,
    expected_trials: int, limit: int = 10000, max_rows: int = 200000,
    query_plan: dict[str, Any] | None = None, require_known_context: bool = False,
    require_eligible_fact_context: bool = False,
) -> dict[str, Any]:
    """Grade repeated independently captured answer/context pairs.

    Require matching acquisition IDs within pairs and distinct IDs between
    pairs. No per-case stability is computed for an incomplete matrix.
    max_rows counts both observation and context rows; not bytes or tokens.
    IDs detect accidental replay, not proof of independent acquisition.
    """
    from .context import grade_context_suite, _context_policy
    from .identity import check_capture_pair

    if type(expected_trials) is not int or expected_trials < 2:
        raise ContractError("expected_trials must be an integer of at least two")
    if type(max_rows) is not int or max_rows < 1:
        raise ContractError("max_rows must be a positive integer")
    require_known_context = _context_policy(require_known_context, require_eligible_fact_context)
    if not isinstance(trials, list):
        raise ContractError("trials must be a list of observation/context pairs")
    cases = _planned_cases(corpus, query_plan, limit=limit)
    if not cases:
        raise ContractError("repeat grading requires a nonempty query matrix")
    expected_rows = 2 * len(cases) * expected_trials
    if 2 * len(cases) * max(expected_trials, len(trials)) > max_rows:
        raise ContractError("repeat context matrix exceeds max_rows")
    actual_rows = 0
    seen = set()
    for pair in trials:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ContractError("each trial requires an observation/context pair")
        observations, contexts = pair
        if (not isinstance(observations, dict) or not isinstance(contexts, dict)
                or not isinstance(observations.get("observations"), list)
                or not isinstance(contexts.get("contexts"), list)):
            raise ContractError("each pair must contain observation and context arrays")
        check_capture_pair(observations, contexts, True)
        capture_id = capture_id_from(observations)
        if capture_id in seen:
            raise ContractError("duplicate trial capture_id; use distinct acquisitions")
        seen.add(capture_id)
        actual_rows += len(observations["observations"]) + len(contexts["contexts"])
        if actual_rows > max_rows:
            raise ContractError("repeat context rows exceed max_rows")

    dimensions = {
        "value_correct": "value_ok", "evidence_correct": "evidence_ok",
        "citations_in_context": "citations_in_context", "base_passed": "base_passed",
        "passed": "passed",
    }
    if require_known_context:
        dimensions["known_context_passed"] = "context_knowledge_ok"
    if require_eligible_fact_context:
        dimensions["eligible_fact_context_passed"] = "context_fact_eligibility_ok"
    totals = dict.fromkeys(("total", *dimensions), 0)
    counts = {case["case_id"]: {**dict.fromkeys(dimensions, 0), "failed_trials": []}
              for case in cases}
    details = []
    for number, (observations, contexts) in enumerate(trials, 1):
        report = grade_context_suite(
            corpus, observations, contexts, limit=limit, query_plan=query_plan,
            require_capture_id=True, require_known_context=require_known_context,
            require_eligible_fact_context=require_eligible_fact_context,
        )
        details.append({"trial": number, "summary": report["summary"],
                        "observation_coverage": report["observation_coverage"],
                        "context_coverage": report["context_coverage"]})
        for key in totals:
            totals[key] += report["summary"][key]
        for result in report["results"]:
            entry = counts.get(result["case_id"])
            if entry is not None:
                for name, key in dimensions.items():
                    entry[name] += result[key]
                if not result["passed"]:
                    entry["failed_trials"].append(number)
    complete = len(trials) == expected_trials and all(
        row["observation_coverage"]["complete"] and row["context_coverage"]["complete"]
        for row in details
    )
    per_case = None
    stability = None
    if complete:
        per_case = [{**case, **counts[case["case_id"]]} for case in cases]
        stability = {
            "always_passed": sum(row["passed"] == expected_trials for row in per_case),
            "never_passed": sum(row["passed"] == 0 for row in per_case),
            "intermittent_full": sum(0 < row["passed"] < expected_trials for row in per_case),
            "intermittent_value": sum(0 < row["value_correct"] < expected_trials for row in per_case),
            "intermittent_evidence": sum(0 < row["evidence_correct"] < expected_trials for row in per_case),
            "intermittent_membership": sum(0 < row["citations_in_context"] < expected_trials for row in per_case),
        }
        if require_known_context:
            stability["intermittent_knowledge"] = sum(
                0 < row["known_context_passed"] < expected_trials for row in per_case
            )
        if require_eligible_fact_context:
            stability["intermittent_fact_eligibility"] = sum(
                0 < row["eligible_fact_context_passed"] < expected_trials for row in per_case
            )
    return {"corpus_sha256": corpus.sha256, "expected_trials": expected_trials,
            **({"require_eligible_fact_context": True} if require_eligible_fact_context else {}),
            "observed_trials": len(trials), "tagged_trials": len(seen),
            "require_known_context": require_known_context,
            "expected_cases_per_trial": len(cases), "expected_rows": expected_rows,
            "observed_rows": actual_rows, "coverage_complete": complete,
            "all_passed": complete and totals["passed"] == totals["total"],
            "summary": totals, "trial_results": details, "stability": stability, "cases": per_case}
