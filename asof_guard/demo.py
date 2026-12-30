"""Bundled synthetic demonstration, not a model benchmark."""
from __future__ import annotations

from importlib.resources import files
import json

from .core import Corpus, Query, grade
from .capture import capture_suite
from .suite import grade_suite


def load_demo_corpus():
    return json.loads(files("asof_guard").joinpath("demo_corpus.json").read_text(encoding="utf-8"))


def retrieve_cards(rows, query, *, point_in_time):
    """Select model-facing evidence cards, separately from any response."""
    candidates = []
    for row in rows:
        if row["fact"] != query["fact"]:
            continue
        effective = query["effective_on"]
        if effective < row["effective_from"] or (row.get("effective_to") and effective >= row["effective_to"]):
            continue
        if point_in_time:
            known = query["known_on"]
            if known < row["known_from"] or (row.get("known_to") and known >= row["known_to"]):
                continue
        candidates.append(row)
    if not candidates or (point_in_time and len(candidates) != 1):
        return []
    # A common bug: use the most recently published candidate even when
    # the question asks about an earlier knowledge cutoff.
    selected = max(candidates, key=lambda r: (r["known_from"], r["effective_from"], r["source_id"]))
    return [{"source_id": selected["source_id"], "value": selected["value"]}]


def retrieve(rows, query, *, point_in_time):
    """Script a response from the toy retriever, without the expected grade."""
    cards = retrieve_cards(rows, query, point_in_time=point_in_time)
    if not cards:
        return {"status": "abstain", "source_ids": []}
    selected = cards[0]
    return {"status": "answer", "value": selected["value"], "source_ids": [selected["source_id"]]}


def context_ids(cards):
    """Capture IDs from a serialized input, never from the answer object."""
    serialized = json.dumps(cards, ensure_ascii=False)
    return [card["source_id"] for card in json.loads(serialized) if "source_id" in card]


def knowledge_cards(rows, query, *, contaminated):
    cards = retrieve_cards(rows, query, point_in_time=True)
    if contaminated:
        # Independent renderer bug: append not-yet-known same-fact records.
        # Sort IDs for stable replay even if input rows are reordered.
        future = sorted(
            (row for row in rows if row["fact"] == query["fact"]
             and row["known_from"] > query["known_on"]), key=lambda row: row["source_id"])
        cards.extend({"source_id": row["source_id"], "value": row["value"]} for row in future)
    return cards


def capture(rows, *, point_in_time):
    corpus = Corpus.from_json(rows)
    return capture_suite(corpus, lambda query: retrieve(rows, query, point_in_time=point_in_time))



def demo_report():
    rows = load_demo_corpus()
    corpus = Corpus.from_json(rows)
    sample_query = {"fact": "refund_days", "effective_on": "2026-02-10",
                    "known_on": "2026-02-10"}
    query = Query.from_dict(sample_query)
    reports = {}
    sample = {"query": sample_query}
    for name, point_in_time in [("effective_only", False), ("as_of", True)]:
        observed = retrieve(rows, sample_query, point_in_time=point_in_time)
        sample[name] = {"response": observed, **grade(corpus, query, observed)}
        full = grade_suite(corpus, capture(rows, point_in_time=point_in_time),
                           require_complete=True)
        reports[name] = {**full["summary"], "coverage_complete": full["coverage"]["complete"],
                         "correct_value_wrong_evidence": sum(
                             r["value_ok"] and not r["evidence_ok"] for r in full["results"])}
    return {"fixture": "synthetic_refund_policy", "corpus_sha256": corpus.sha256,
            "sample": sample, "boundary_replay": reports}


def render_demo(report):
    sample = report["sample"]
    bad, good = sample["effective_only"], sample["as_of"]
    comparison = report["boundary_replay"]
    def view(result):
        return (str(result["response"]["value"]) + " days, " +
                ", ".join(result["response"]["source_ids"]))
    baseline, fixed = comparison["effective_only"], comparison["as_of"]
    return "\n".join([
        "AsOf Guard | Offline synthetic demonstration",
        "Question: What refund window applied on 2026-02-10, as known that day?",
        f"Effective-date only: {view(bad)}",
        f"  Value: {'PASS' if bad['value_ok'] else 'FAIL'} | Evidence: {'PASS' if bad['evidence_ok'] else 'FAIL'}",
        "  " + ", ".join(bad["issues"]),
        f"Both dates: {view(good)}",
        f"  Value: {'PASS' if good['value_ok'] else 'FAIL'} | Evidence: {'PASS' if good['evidence_ok'] else 'FAIL'}",
        "",
        f"Full boundary replay: {baseline['passed']}/{baseline['total']} -> {fixed['passed']}/{fixed['total']}",
        f"Baseline correct value, wrong evidence: {baseline['correct_value_wrong_evidence']}",
        "This is a scripted retrieval example, not an LLM accuracy test.",
    ])


def context_demo_report():
    """Replay fixed correct responses with different simulated input contexts."""
    from .capture import capture_context_suite
    from .context import grade_context_suite

    rows = load_demo_corpus()
    corpus = Corpus.from_json(rows)
    reports = {}
    sample = None
    fixed_observations = None
    identical = True
    for mode in ("eligible", "latest", "removed_ids"):
        def respond(query):
            # Independent simulated retrieval input; never extract from the
            # response that will be graded. Deliberately scripted, no model.
            cards = retrieve_cards(rows, query, point_in_time=mode != "latest")
            if mode == "removed_ids":
                cards = [{"value": card["value"]} for card in cards]
            return {"response": retrieve(rows, query, point_in_time=True),
                    "context_source_ids": context_ids(cards)}

        observations, contexts = capture_context_suite(corpus, respond)
        if fixed_observations is None:
            fixed_observations = observations
        identical = identical and fixed_observations == observations
        graded = grade_context_suite(corpus, observations, contexts)
        reports[mode] = {**graded["summary"], "all_passed": graded["all_passed"],
                         "coverage_complete": (graded["observation_coverage"]["complete"]
                                               and graded["context_coverage"]["complete"])}
        if mode == "latest":
            for row, context, result in zip(observations["observations"],
                                            contexts["contexts"], graded["results"]):
                if result["base_passed"] and "CITATION_NOT_IN_CONTEXT" in result["issues"]:
                    sample = {"query": row["query"], "response": row["response"],
                              "context_source_ids": context["source_ids"],
                              "issues": result["issues"]}
                    break

    demonstrated = (identical and sample is not None and
                    all(r["coverage_complete"] and r["base_passed"] == r["total"] > 0
                        for r in reports.values()) and
                    reports["eligible"]["all_passed"] and
                    not reports["latest"]["all_passed"] and
                    not reports["removed_ids"]["all_passed"])
    return {"fixture": "synthetic_refund_policy", "corpus_sha256": corpus.sha256,
            "identical_scripted_responses": identical, "sample": sample,
            "context_replay": reports, "demonstrated": demonstrated}


def render_context_demo(report):
    counts = report["context_replay"]
    lines = ["AsOf Guard | Offline context membership demonstration",
             "Same scripted responses in each condition. No model calls."]
    for label, key in (("Eligible context", "eligible"),
                       ("Latest context", "latest"),
                       ("Eligible context, source IDs removed", "removed_ids")):
        row = counts[key]
        lines.append(f"{label}: ordinary {row['base_passed']}/{row['total']}, "
                     f"with context {row['passed']}/{row['total']}")
    if report["sample"] is not None:
        sample = report["sample"]
        lines.extend(["", "Example of a correct answer with missing evidence in context:",
                      f"  Query: {json.dumps(sample['query'], ensure_ascii=False)}",
                      f"  Answer: {json.dumps(sample['response'], ensure_ascii=False)}",
                      f"  Visible source IDs: {json.dumps(sample['context_source_ids'])}",
                      "  " + ", ".join(sample["issues"])])
    lines.append("Scripted counterfactual, not a model accuracy or provenance-authentication test.")
    return "\n".join(lines)


def knowledge_demo_report():
    """Hold correct scripted responses and citations fixed; add future context."""
    from .capture import capture_context_suite
    from .context import grade_context_suite

    rows = load_demo_corpus()
    corpus = Corpus.from_json(rows)
    reports = {}
    sample = None
    fixed_observations = None
    identical = True
    for mode in ("eligible", "future"):
        def respond(raw_query):
            cards = knowledge_cards(rows, raw_query, contaminated=mode == "future")
            # The scripted response is generated independently and remains
            # identical even in the contaminated condition (not a model).
            return {"response": retrieve(rows, raw_query, point_in_time=True),
                    "context_source_ids": context_ids(cards)}

        observations, contexts = capture_context_suite(corpus, respond)
        if fixed_observations is None:
            fixed_observations = observations
        identical = identical and fixed_observations == observations
        ordinary = grade_context_suite(corpus, observations, contexts)
        strict = grade_context_suite(corpus, observations, contexts, require_known_context=True)
        reports[mode] = {
            "total": ordinary["summary"]["total"],
            "membership_passed": ordinary["summary"]["passed"],
            "strict_passed": strict["summary"]["passed"],
            "future_context_cases": sum("FUTURE_CONTEXT_KNOWLEDGE" in r["issues"] for r in strict["results"]),
            "coverage_complete": strict["observation_coverage"]["complete"] and strict["context_coverage"]["complete"],
            "membership_all_passed": ordinary["all_passed"],
            "strict_all_passed": strict["all_passed"],
        }
        if mode == "future":
            for row, context, result in zip(observations["observations"], contexts["contexts"], strict["results"]):
                if (row["response"]["status"] == "answer" and result["base_passed"]
                        and result["citations_in_context"] and result["future_context_source_ids"]):
                    sample = {"query": row["query"], "response": row["response"],
                              "context_source_ids": context["source_ids"],
                              "future_context_source_ids": result["future_context_source_ids"],
                              "issues": result["issues"]}
                    break
    clean, contaminated = reports["eligible"], reports["future"]
    demonstrated = (
        identical and sample is not None and
        all(r["coverage_complete"] and r["membership_all_passed"] and r["total"] > 0 for r in reports.values())
        and clean["strict_all_passed"] and not contaminated["strict_all_passed"]
        and contaminated["future_context_cases"] > 0
        and contaminated["strict_passed"] == contaminated["total"] - contaminated["future_context_cases"]
    )
    return {"fixture": "synthetic_refund_policy", "corpus_sha256": corpus.sha256,
            "identical_scripted_responses": identical, "sample": sample,
            "knowledge_replay": reports, "demonstrated": demonstrated}


def render_knowledge_demo(report):
    lines = ["AsOf Guard | Offline uncited future-evidence demonstration",
             "Same scripted answers and citations in each condition. No model calls."]
    for label, key in (("Eligible context", "eligible"), ("Eligible + future evidence", "future")):
        row = report["knowledge_replay"][key]
        lines.append(f"{label}: membership {row['membership_passed']}/{row['total']}, "
                     f"strict knowledge {row['strict_passed']}/{row['total']}")
    if report["sample"] is not None:
        sample = report["sample"]
        lines.extend(["", "Example: correct citation, but additional evidence was not yet known:",
                      f"  Query: {json.dumps(sample['query'], ensure_ascii=False)}",
                      f"  Answer: {json.dumps(sample['response'], ensure_ascii=False)}",
                      f"  Visible source IDs: {json.dumps(sample['context_source_ids'])}",
                      f"  Future source IDs: {json.dumps(sample['future_context_source_ids'])}",
                      "  " + ", ".join(sample["issues"])])
    lines.append("Deliberately planted leakage; not a measured model failure rate.")
    return "\n".join(lines)
