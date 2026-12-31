"""Build a plain-language AI memory walkthrough from verified Python replay."""
from __future__ import annotations

import json
from pathlib import Path

from examples.agent_memory.replay import CASES, EVENTS, MODES, replay, response

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LABELS = {
    "two-clock": "Use only eligible memories",
    "latest-only": "Always use the newest memory",
    "effective-only": "Effective date only",
    "known-history": "Correct citation + old memories",
    "future-context": "Correct citation + future memories",
}


def model():
    report = replay()
    eligible = replay(eligible_fact_context=True)
    cases = []
    for effective, known, _, _ in CASES:
        query = dict(fact="workspace_plan", effective_on="2026-" + effective,
                     known_on="2026-" + known)
        rows = {}
        for mode in MODES:
            row = next(r for r in report[mode]["cases"] if r["query"] == query)
            strong = next(r for r in eligible[mode]["cases"] if r["query"] == query)
            observed = response(query, mode)
            rows[mode] = {
                "response": observed["response"], "context_ids": observed["context_source_ids"],
                **{k: row[k] for k in ("passed", "value_ok", "evidence_ok", "context_knowledge_ok",
                                       "future_context_source_ids", "issues")},
                "eligible": {k: strong[k] for k in ("passed", "context_fact_eligibility_ok",
                                                        "ineligible_fact_context_source_ids", "issues")},
            }
        expected = next(r["expected"] for r in report["two-clock"]["cases"] if r["query"] == query)
        cases.append(dict(query=query, expected=expected, modes=rows))
    return dict(events=EVENTS, cases=cases,
                modes=[dict(key=mode, label=LABELS[mode], summary=report[mode]["summary"],
                            eligible_summary=eligible[mode]["summary"]) for mode in MODES])


def render():
    template = (HERE / "memory_playground_template.html").read_text(encoding="utf-8")
    data = json.dumps(model(), separators=(",", ":"), ensure_ascii=True).replace("<", "\\u003c")
    if template.count("__MEMORY_DATA__") != 1:
        raise ValueError("invalid memory playground template")
    return template.replace("__MEMORY_DATA__", data)


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    target = ROOT / "docs/memory.html"
    html = render()
    if args.check:
        if target.read_text(encoding="utf-8") != html:
            raise SystemExit("Memory playground is out of date.")
    else:
        target.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
