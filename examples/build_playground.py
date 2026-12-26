"""Build a zero-dependency static playground from actual Python fixture reports."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from asof_guard import Corpus, grade_suite
from examples.retrieval_demo import capture as capture_refund
from examples.pep719.replay import capture as capture_pep

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def dataset(label, source, corpus, bad, good):
    reports = [grade_suite(corpus, data, require_complete=True) for data in (bad, good)]
    before, after = reports
    observations = [{x["case_id"]: x["response"] for x in d["observations"]} for d in (bad, good)]
    improved = {r["case_id"]: r for r in after["results"]}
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
        selected.append({"label": title, "case_id": case_id, "query": match["query"],
                         "expected": match["expected"],
                         "baseline": {"response": observations[0][case_id], "grade": {
                             k: match[k] for k in ("passed", "value_ok", "evidence_ok", "issues")}},
                         "fixed": {"response": observations[1][case_id], "grade": {
                             k: improved[case_id][k] for k in ("passed", "value_ok", "evidence_ok", "issues")}}})
    return {"label": label, "source": source, "corpus_sha256": corpus.sha256,
            "before": before["summary"], "after": after["summary"],
            "hidden": sum(x["value_ok"] and not x["evidence_ok"] for x in before["results"]),
            "cases": selected}


def model():
    rows = json.loads((HERE / "corpus.json").read_text(encoding="utf-8"))
    refund = dataset("Synthetic refund policy", "https://github.com/Akashsinghpanwar/asof-guard/tree/main/examples",
                     Corpus.from_json(rows), capture_refund(rows, point_in_time=False),
                     capture_refund(rows, point_in_time=True))
    pep = dataset("Real PEP 719 archive", "https://github.com/Akashsinghpanwar/asof-guard/tree/main/examples/pep719",
                  Corpus.from_json(json.loads((HERE / "pep719/corpus.json").read_text(encoding="utf-8"))),
                  capture_pep(False), capture_pep(True))
    return {"datasets": [refund, pep]}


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
    target = ROOT / "docs/index.html"
    html = render()
    if args.check:
        if target.read_text(encoding="utf-8") != html:
            raise SystemExit("Playground out of date; regenerate it.")
    else:
        target.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
