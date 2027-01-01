"""Four government publications; exact edition regression, not a model benchmark."""
from datetime import date, timedelta
import json
from pathlib import Path
from uuid import uuid4

from asof_guard import Corpus, capture_context_suite, grade_context_suite, make_query_plan

HERE = Path(__file__).resolve().parent
# Independent manually checked reference table. Each fact belongs to one
# scheduled event and is held to a latest-published-edition citation contract.
EVENTS = {
    "eac": dict(day="2026-12-15", first="2026-11-23", correction="2026-12-03",
                original_id="2026-23787", correction_id="2026-24574",
                values={"meeting_day": ("2026-12-15", "2026-12-15"),
                        "start_et": ("09:00", "08:30"), "end_et": ("16:30", "16:30"),
                        "registration_deadline": ("2026-12-08", "2026-12-08")}),
    "faa": dict(day="2026-05-06", first="2026-03-20", correction="2026-04-14",
                original_id="2026-05494", correction_id="2026-07161",
                values={"meeting_day": ("2026-05-06", "2026-05-06"),
                        "start_et": ("17:00", "17:00"), "end_et": ("19:00", "19:00"),
                        "comment_deadline": ("2026-06-05", "2026-06-05")}),
}

def shift(day, amount):
    return (date.fromisoformat(day) + timedelta(days=amount)).isoformat()

def make_fixture():
    rows, queries, expected = [], [], {}
    for event, e in EVENTS.items():
        for field, (old, new) in e["values"].items():
            fact = event + "." + field
            old_id = e["original_id"] + "#" + field
            new_id = e["correction_id"] + "#" + field
            common = dict(fact=fact, effective_from=e["day"], effective_to=shift(e["day"],1))
            rows.extend([
                dict(**common, source_id=old_id, value=old, known_from=e["first"], known_to=e["correction"]),
                dict(**common, source_id=new_id, value=new, known_from=e["correction"]),
            ])
            # Frozen dates and independently specified outcomes, including
            # before both publications and one day outside the event scope.
            for effective, cutoff, value, source in [
                (e["day"], shift(e["first"],-1), None, None),
                (e["day"], e["first"], old, old_id),
                (e["day"], shift(e["correction"],-1), old, old_id),
                (e["day"], e["correction"], new, new_id),
                (e["day"], shift(e["correction"],1), new, new_id),
                (shift(e["day"],1), e["correction"], None, None),
            ]:
                q = dict(fact=fact, effective_on=effective, known_on=cutoff)
                queries.append(q)
                expected[(fact,effective,cutoff)] = (value,source)
    corpus = Corpus.from_json(rows)
    return corpus, make_query_plan(corpus,queries), expected

def response_for(q, mode, source_records):
    event, field = q["fact"].split(".")
    docs = sorted((r for r in source_records if r["event"] == event), key=lambda r:r["published"])
    valid_day = docs[0]["values"]["meeting_day"] == q["effective_on"]
    known = [r for r in docs if r["published"] <= q["known_on"]]
    eligible = known[-1:] if valid_day else []
    if mode == "latest":
        chosen = docs[-1:] if valid_day else []
        input_docs = chosen
    else:
        chosen = eligible
        input_docs = chosen
        if mode == "future" and valid_day:
            input_docs = chosen + [r for r in docs if r["published"] > q["known_on"]]
        if mode == "stale" and valid_day:
            input_docs = known
    # Capture IDs from serialized input independently of scripted answers.
    cards = [{"source_id": r["document"]+"#"+field, "value": r["values"][field]}
             for r in input_docs]
    payload = json.dumps(cards)
    result = (dict(status="answer", value=chosen[-1]["values"][field],
                   source_ids=[chosen[-1]["document"]+"#"+field])
              if chosen else dict(status="abstain", source_ids=[]))
    return dict(response=result, context_source_ids=[r["source_id"] for r in json.loads(payload)])

def replay(*, eligible_fact=False):
    corpus, plan, expected = make_fixture()
    source = json.loads((HERE/"sources.json").read_text(encoding="utf-8"))
    result = {}
    for mode in ("clean", "latest", "future", "stale"):
        pair = capture_context_suite(corpus, lambda q:response_for(q,mode,source),
                                     query_plan=plan, capture_id=uuid4().hex)
        if mode == "clean":
            for r in pair[0]["observations"]:
                q, response = r["query"], r["response"]
                val, sid = expected[(q["fact"],q["effective_on"],q["known_on"])]
                if response != (dict(status="answer",value=val,source_ids=[sid]) if sid else
                                 dict(status="abstain",source_ids=[])):
                    raise AssertionError("clean output differs from independently authored gold")
        report = grade_context_suite(corpus,*pair,query_plan=plan,require_capture_id=True,require_known_context=True)
        result[mode] = dict(summary=report["summary"],
                            correct_value_wrong_edition=sum(r["value_ok"] and not r["evidence_ok"] for r in report["results"]),
                            coverage=report["observation_coverage"]["complete"] and report["context_coverage"]["complete"])
        if eligible_fact:
            strict = grade_context_suite(corpus,*pair,query_plan=plan,require_capture_id=True,require_eligible_fact_context=True)
            result[mode]["eligible_fact_passed"] = strict["summary"]["passed"]
    return result

if __name__ == "__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--eligible-fact",action="store_true",help="requires development/0.6.0")
    args=p.parse_args()
    print(json.dumps(replay(eligible_fact=args.eligible_fact),indent=2))
