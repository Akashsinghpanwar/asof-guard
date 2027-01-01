"""Offline SQLite example: stop outdated policy cards reaching a chatbot."""
import argparse
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from asof_guard import Corpus, capture_context_suite, make_query_plan

# Independently maintained trusted historical manifest; synthetic data.
REFERENCE = [
    dict(source_id="allowance-jan", fact="daily_allowance", value=40,
         effective_from="2026-01-01", effective_to="2026-02-01", known_from="2026-01-01"),
    dict(source_id="allowance-feb", fact="daily_allowance", value=50,
         effective_from="2026-02-01", known_from="2026-02-05", known_to="2026-03-01"),
    dict(source_id="allowance-corrected", fact="daily_allowance", value=50,
         effective_from="2026-02-01", known_from="2026-03-01"),
    dict(source_id="currency-note", fact="currency", value="GBP",
         effective_from="2026-01-01", known_from="2026-01-01"),
]
# Separate application data, as actually stored in its update journal.
EVENTS = [
    ("allowance-jan", "daily_allowance", 40, "2026-01-01", "2026-02-01", "2026-01-01"),
    ("allowance-feb", "daily_allowance", 50, "2026-02-01", None, "2026-02-05"),
    ("allowance-corrected", "daily_allowance", 50, "2026-02-01", None, "2026-03-01"),
    ("currency-note", "currency", "GBP", "2026-01-01", None, "2026-01-01"),
]
# Explicit expectations across expiry, late arrival and same-value correction.
CASES = [
    ("2026-01-31", "2026-01-31", 40, "allowance-jan"),
    ("2026-02-01", "2026-02-01", None, None),
    ("2026-02-04", "2026-02-04", None, None),
    ("2026-02-05", "2026-02-05", 50, "allowance-feb"),
    ("2026-02-15", "2026-02-28", 50, "allowance-feb"),
    ("2026-02-15", "2026-03-01", 50, "allowance-corrected"),
]
def capture(mode):
    corpus = Corpus.from_json(REFERENCE)
    plan = make_query_plan(corpus, [dict(fact="daily_allowance", effective_on=day,
                                        known_on=cutoff) for day, cutoff, _, _ in CASES])
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE journal(id TEXT PRIMARY KEY, fact TEXT, value, active TEXT, expires TEXT, recorded TEXT)")
        db.executemany("INSERT INTO journal VALUES (?, ?, ?, ?, ?, ?)", EVENTS)
        def application(q):
            # Read-only test query, not a model call. Simulated answer selected
            # before the controlled extra context is appended.
            answer = db.execute(
                """SELECT id,value FROM journal WHERE fact=? AND active<=?
                   AND (expires IS NULL OR expires>?) AND recorded<=?
                   ORDER BY recorded DESC,id LIMIT 1""",
                (q["fact"], q["effective_on"], q["effective_on"], q["known_on"]),
            ).fetchone()
            cards = [answer] if answer else []
            if mode == "stale":
                cards = db.execute("SELECT id,value FROM journal WHERE fact=? AND recorded<=? ORDER BY id",
                                   (q["fact"], q["known_on"])).fetchall()
            elif mode == "future":
                cards = db.execute("SELECT id,value FROM journal WHERE fact=? ORDER BY id", (q["fact"],)).fetchall()
            cards.extend(db.execute("SELECT id,value FROM journal WHERE fact='currency' AND recorded<=?",
                                    (q["known_on"],)).fetchall())
            model_input = json.dumps([dict(source_id=source, value=value) for source, value in cards])
            captured = [card["source_id"] for card in json.loads(model_input)]
            result = (dict(status="answer", source_ids=[answer[0]], value=answer[1]) if answer
                      else dict(status="abstain", source_ids=[]))
            return dict(response=result, context_source_ids=captured)
        obs, ctx = capture_context_suite(corpus, application, query_plan=plan, capture_id=uuid4().hex)
        return plan, obs, ctx
    finally:
        db.close()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--mode", choices=("clean", "stale", "future"), default="clean")
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    plan, obs, ctx = capture(args.mode)
    for name, obj in (("corpus.json", REFERENCE), ("plan.json", plan),
                      ("observations.json", obs), ("contexts.json", ctx)):
        (args.output / name).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
