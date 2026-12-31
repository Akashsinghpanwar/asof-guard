"""Same correct answers, but already-known stale memory enters context."""
from pathlib import Path
import argparse
import json
import uuid

from asof_guard import Corpus, capture_context_suite, grade_context_suite, make_query_plan
from examples.agent_memory.replay import ORACLE, EVENTS, CASES, response

# Known other-fact background may legitimately be included, even if outside
# that other fact's effective interval. This is a target-fact policy only.
BACKGROUND = dict(source_id="other-background", fact="workspace_theme", value="Dark",
                  effective_from="2026-01-01", effective_to="2026-01-15", known_from="2026-01-01")


def build():
    corpus = Corpus.from_json(ORACLE + [BACKGROUND])
    queries = [dict(fact="workspace_plan", effective_on="2026-" + effective,
                    known_on="2026-" + known) for effective, known, _, _ in CASES]
    plan = make_query_plan(corpus, queries)

    def respond(q, mode):
        original = response(q, "two-clock")
        ids = original["context_source_ids"]
        if mode == "known-history":
            ids = [e["id"] for e in EVENTS if e["recorded"] <= q["known_on"]]
        # Only include IDs from the actual scripted serialized input.
        cards = [e for e in EVENTS if e["id"] in ids]
        cards.append({"id": BACKGROUND["source_id"], "value": BACKGROUND["value"]})
        context = json.dumps(cards)
        return dict(response=original["response"], context_source_ids=[c["id"] for c in json.loads(context)])

    clean = capture_context_suite(corpus, lambda q: respond(q, "selected"), query_plan=plan, capture_id=uuid.uuid4().hex)
    stale = capture_context_suite(corpus, lambda q: respond(q, "known-history"), query_plan=plan, capture_id=uuid.uuid4().hex)
    return corpus, plan, clean, stale


def archive_replay():
    """Replay the existing frozen fixtures using every already-known version."""
    from examples.retrieval_demo import retrieve
    root = Path(__file__).resolve().parents[1]
    out = {}
    for label, path in (("refund", root / "corpus.json"), ("pep719", root / "pep719/corpus.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        corpus = Corpus.from_json(raw)

        def respond(q):
            answer = retrieve(raw, q, point_in_time=True)
            cards = [r for r in raw if r["fact"] == q["fact"] and r["known_from"] <= q["known_on"]]
            rendered = json.dumps(cards)
            return dict(response=answer, context_source_ids=[r["source_id"] for r in json.loads(rendered)])

        pair = capture_context_suite(corpus, respond, capture_id=uuid.uuid4().hex)
        out[label] = {
            "known": grade_context_suite(corpus, *pair, require_capture_id=True,
                                          require_known_context=True)["summary"],
            "eligible": grade_context_suite(corpus, *pair, require_capture_id=True,
                                             require_eligible_fact_context=True)["summary"],
        }
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path, help="write fixture captures to a new directory")
    parser.add_argument("--archives", action="store_true", help="also replay frozen refund and PEP 719 fixtures")
    args = parser.parse_args()
    corpus, plan, clean, stale = build()
    if args.write is not None:
        args.write.mkdir(parents=True, exist_ok=False)
        for name, obj in (("corpus.json", ORACLE + [BACKGROUND]), ("plan.json", plan),
                          ("clean.json", clean[0]), ("clean-context.json", clean[1]),
                          ("stale.json", stale[0]), ("stale-context.json", stale[1])):
            (args.write / name).write_text(json.dumps(obj, indent=2), encoding="utf-8")
    reports = {}
    for label, pair in (("selected", clean), ("known-history", stale)):
        reports[label] = {}
        for gate in ("known", "eligible"):
            report = grade_context_suite(corpus, *pair, query_plan=plan,
                                         require_capture_id=True, require_known_context=gate=="known",
                                         require_eligible_fact_context=gate=="eligible")
            reports[label][gate] = report["summary"]
    if args.archives:
        reports["archives"] = archive_replay()
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
