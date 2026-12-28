"""Retrospective prefix audits of the frozen five-edition public archive."""
from datetime import date, timedelta
import json
from pathlib import Path

from asof_guard import Corpus, audit_history


def audit_archive(rows):
    days = sorted({r["known_from"] for r in rows})
    prefixes = []
    for next_day in days[1:]:
        cutoff = (date.fromisoformat(next_day) - timedelta(days=1)).isoformat()
        previous = Corpus.from_json([r for r in rows if r["known_from"] < next_day])
        current = Corpus.from_json([r for r in rows if r["known_from"] <= next_day])
        report = audit_history(previous, current, known_through=cutoff)
        prefixes.append({"next_revision": next_day, "known_through": cutoff,
                         "queries_checked": report["queries_checked"],
                         "changed_decisions": report["changed_decisions"]})
    previous = Corpus.from_json([r for r in rows if r["known_from"] < days[-1]])
    latest_only = Corpus.from_json([r for r in rows if r["known_from"] == days[-1]])
    destructive = audit_history(previous, latest_only, known_through=prefixes[-1]["known_through"])
    return {"archive_prefixes": prefixes,
            "latest_only_manifest": {key: destructive[key] for key in
                ("known_through", "queries_checked", "changed_decisions", "history_preserved")}}


if __name__ == "__main__":
    rows = json.loads(Path(__file__).with_name("corpus.json").read_text(encoding="utf-8"))
    print(json.dumps(audit_archive(rows), indent=2))
