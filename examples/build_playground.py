"""Build a zero-dependency static playground from actual Python fixture reports."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from asof_guard import Corpus, Query, grade_suite, grade_context_suite
from examples.retrieval_demo import capture as capture_refund, retrieve
from examples.pep719.replay import capture as capture_pep

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def dataset(label, source, corpus, bad, good, rows):
    reports = [grade_suite(corpus, data, require_complete=True) for data in (bad, good)]
    before, after = reports
    observations = [{x["case_id"]: x["response"] for x in d["observations"]} for d in (bad, good)]
    improved = {r["case_id"]: r for r in after["results"]}
    # Independent scripted context at the retrieval boundary. Keep the
    # corrected answer fixed in both counterfactual conditions.
    context_reports = {}
    for label_key in ("eligible", "latest", "future"):
        captured = []
        for case in corpus.query_cases():
            query = Query.from_dict(case["query"])
            ids = retrieve(rows, case["query"], point_in_time=label_key != "latest")["source_ids"]
            if label_key == "future":
                # Artificially add uncited, future same-fact records without
                # changing the independent scripted answer or citation.
                ids = ids + [r.source_id for r in corpus.records
                             if r.fact == query.fact and r.known_from > query.known_on]
            captured.append({"case_id": case["case_id"], "source_ids": ids})
        context = {"corpus_sha256": corpus.sha256, "contexts": captured}
        report = grade_context_suite(corpus, good, context)
        strict = grade_context_suite(corpus, good, context, require_known_context=True)
        context_reports[label_key] = {
            "summary": {**report["summary"], "strict_passed": strict["summary"]["passed"],
                        "known_context_passed": strict["summary"]["known_context_passed"]},
            "rows": {r["case_id"]: r for r in report["results"]},
            "strict_rows": {r["case_id"]: r for r in strict["results"]},
            "ids": {r["case_id"]: r["source_ids"] for r in context["contexts"]},
        }
    categories = [
        ("Same value, wrong citation", lambda x: x["value_ok"] and not x["evidence_ok"] and x["expected"]["status"] == "answer"),
        ("Wrong value or status", lambda x: not x["value_ok"] and x["expected"]["status"] == "answer"),
        ("Should abstain", lambda x: x["expected"]["status"] == "abstain" and not x["passed"]),
        ("Correctly answered", lambda x: x["passed"] and x["expected"]["status"] == "answer"),
    ]
    selected = []
    for title, predicate in categories:
        match = next((r for r in before["results"] if predicate(r)), None)
        if match is None:
            # The browser contains only actual cases, not invented examples.
            continue
        case_id = match["case_id"]
        contexts = {}
        for key, ctx in context_reports.items():
            row = ctx["rows"][case_id]
            strict = ctx["strict_rows"][case_id]
            contexts[key] = {"source_ids": ctx["ids"][case_id], "passed": row["passed"],
                             "citations_in_context": row["citations_in_context"], "issues": row["issues"],
                             "strict_passed": strict["passed"],
                             "context_knowledge_ok": strict["context_knowledge_ok"],
                             "future_source_ids": strict["future_context_source_ids"],
                             "strict_issues": strict["issues"]}
        selected.append({"contexts": contexts, "label": title, "case_id": case_id, "query": match["query"],
                         "expected": match["expected"],
                         "baseline": {"response": observations[0][case_id], "grade": {
                             k: match[k] for k in ("passed", "value_ok", "evidence_ok", "issues")}},
                         "fixed": {"response": observations[1][case_id], "grade": {
                             k: improved[case_id][k] for k in ("passed", "value_ok", "evidence_ok", "issues")}}})
    return {"label": label, "source": source, "corpus_sha256": corpus.sha256,
            "before": before["summary"], "after": after["summary"],
            "hidden": sum(x["value_ok"] and not x["evidence_ok"] for x in before["results"]),
            "cases": selected, "context_metrics": {k:v["summary"] for k,v in context_reports.items()}}


def model():
    rows = json.loads((HERE / "corpus.json").read_text(encoding="utf-8"))
    refund = dataset("Synthetic refund policy", "https://github.com/Akashsinghpanwar/asof-guard/tree/main/examples",
                     Corpus.from_json(rows), capture_refund(rows, point_in_time=False),
                     capture_refund(rows, point_in_time=True), rows)
    pep_rows = json.loads((HERE / "pep719/corpus.json").read_text(encoding="utf-8"))
    pep = dataset("Real PEP 719 archive", "https://github.com/Akashsinghpanwar/asof-guard/tree/main/examples/pep719",
                  Corpus.from_json(pep_rows), capture_pep(False), capture_pep(True), pep_rows)
    return {"datasets": [{"key": "refund", **refund}, {"key": "pep719", **pep}]}


def render():
    template = (HERE / "playground_template.html").read_text(encoding="utf-8")
    # Never allow a value in serialized JSON to terminate the script tag.
    payload = json.dumps(model(), separators=(",", ":"), ensure_ascii=True).replace("<", "\\u003c")
    if template.count("__ASOF_DATA__") != 1:
        raise ValueError("invalid playground template")
    return template.replace("__ASOF_DATA__", payload)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    from examples.build_memory_playground import render as render_memory
    for target, html in ((ROOT / "docs/index.html", render()),
                         (ROOT / "docs/memory.html", render_memory())):
        if args.check:
            if target.read_text(encoding="utf-8") != html:
                raise SystemExit(f"{target.name} out of date; regenerate the playground.")
        else:
            target.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
