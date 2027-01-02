"""LanceDB physical table history is not source-publication history."""
from datetime import date
import json
from tempfile import TemporaryDirectory
from uuid import uuid4

import lancedb
from asof_guard import Corpus, capture_context_suite, grade_context_suite, make_query_plan

# Independently reviewed synthetic source ledger. Three releases state the
# same response-time policy, but were published at different dates.
ORACLE = [
    dict(source_id="sla-original", fact="response_hours", value=48,
         effective_from="2026-01-01", known_from="2025-12-20", known_to="2026-03-01"),
    dict(source_id="sla-march", fact="response_hours", value=48,
         effective_from="2026-01-01", known_from="2026-03-01", known_to="2026-04-01"),
    dict(source_id="sla-april", fact="response_hours", value=48,
         effective_from="2026-01-01", known_from="2026-04-01"),
]
# Application-side backfill, separate from the oracle; a controlled vector
# ranks more recent editions higher. These are not learned embeddings.
# Ingest occurs long after the historical publication dates.
INDEX = [
    ("sla-original", 48, "2026-01-01", "2025-12-20", "2026-03-01", 3.0),
    ("sla-march", 48, "2026-01-01", "2026-03-01", "2026-04-01", 2.0),
    ("sla-april", 48, "2026-01-01", "2026-04-01", None, 1.0),
]
# Explicit expectations independent of the table and grade results.
CASES = [
    ("2025-12-31", "2026-01-01", None),
    ("2026-01-01", "2025-12-19", None),
    ("2026-01-01", "2025-12-20", "sla-original"),
    ("2026-02-15", "2026-02-28", "sla-original"),
    ("2026-02-15", "2026-03-01", "sla-march"),
    ("2026-03-01", "2026-03-31", "sla-march"),
    ("2026-03-01", "2026-04-01", "sla-april"),
    ("2026-04-02", "2026-04-02", "sla-april"),
    ("2025-12-31", "2026-04-02", None),
    ("2026-01-01", "2026-04-02", "sla-april"),
]
MODES = ("old-snapshot", "latest-effective-only", "latest-postfilter", "latest-prefilter")
OPEN_END = date.max.toordinal() + 1


def day(text):
    return date.fromisoformat(text).toordinal()


def candidate_rows():
    return [dict(source_id=source, fact="response_hours", value=value,
                 effective_start=day(effective), effective_end=OPEN_END,
                 known_start=day(known), known_end=day(stop) if stop else OPEN_END,
                 vector=[score, 0.0])
            for source, value, effective, known, stop, score in INDEX]


def build_table(directory):
    rows = candidate_rows()
    # Two physical commits TODAY. The first contains a partial historical
    # backfill, NOT the table as it existed at any historical source date.
    table = lancedb.connect(directory).create_table("policy", rows[:1])
    old = table.version
    table.add(rows[1:])
    latest = table.version
    assert old < latest and table.count_rows() == 3
    return table, old, latest


def predicate(query, include_knowledge):
    # Only a fixed, trusted fact literal and validated calendar-day integers
    # enter SQL. Never interpolate arbitrary user input into a predicate.
    if query["fact"] != "response_hours":
        raise ValueError("unsupported fixture fact")
    e, k = day(query["effective_on"]), day(query["known_on"])
    result = f"fact = 'response_hours' AND effective_start <= {e} AND effective_end > {e}"
    if include_knowledge:
        result += f" AND known_start <= {k} AND known_end > {k}"
    return result


def capture(table, query, mode):
    if mode not in MODES:
        raise ValueError("unsupported replay mode")
    strict = mode != "latest-effective-only"
    hits = (table.search([0.0, 0.0]).distance_type("l2")
            .where(predicate(query, strict), prefilter=mode != "latest-postfilter")
            .limit(2 if strict else 1)
            .select(["source_id", "value", "_distance"]).to_list())
    # Capture every result's exact source ID from the serialized input,
    # independently of the scripted answer. No LLM or embedding API.
    cards = [{"source_id": row["source_id"], "value": row["value"]} for row in hits]
    visible = json.loads(json.dumps(cards))
    response = (dict(status="answer", value=visible[0]["value"],
                     source_ids=[visible[0]["source_id"]]) if len(visible) == 1
                else dict(status="abstain", source_ids=[]))
    return dict(response=response, context_source_ids=[c["source_id"] for c in visible])


def replay():
    corpus = Corpus.from_json(ORACLE)
    queries = [dict(fact="response_hours", effective_on=e, known_on=k)
               for e, k, _ in CASES]
    plan = make_query_plan(corpus, queries)
    expected = {(e, k): source for e, k, source in CASES}
    reports = {}
    with TemporaryDirectory(prefix="asof-lance-") as directory:
        table, old, latest = build_table(directory)
        for mode in MODES:
            if mode == "old-snapshot":
                table.checkout(old)
                assert table.version == old and table.count_rows() == 1
            else:
                table.checkout_latest()
                assert table.version == latest and table.count_rows() == 3
            obs, ctx = capture_context_suite(corpus, lambda q: capture(table, q, mode),
                                             query_plan=plan, capture_id=uuid4().hex)
            report = grade_context_suite(corpus, obs, ctx, query_plan=plan,
                                         require_eligible_fact_context=True,
                                         require_capture_id=True)
            assert report["observation_coverage"]["complete"]
            assert report["context_coverage"]["complete"]
            # Cross-check the independent case labels, including abstentions.
            correct = 0
            for row in obs["observations"]:
                q, response = row["query"], row["response"]
                source = expected[(q["effective_on"], q["known_on"])]
                if source is None:
                    correct += response == dict(status="abstain", source_ids=[])
                else:
                    correct += response == dict(status="answer", value=48, source_ids=[source])
            assert correct == report["summary"]["base_passed"]
            reports[mode] = dict(version=table.version, summary=report["summary"],
                                 results=report["results"])
        assert [v["version"] for v in table.list_versions()] == [old, latest]
    return reports


def main():
    reports = replay()
    for mode, report in reports.items():
        s = report["summary"]
        print(f"{mode:24} table v{report['version']}  value {s['value_correct']}/{s['total']}  "
              f"exact {s['base_passed']}/{s['total']}  strict {s['passed']}/{s['total']}")
    assert reports["latest-prefilter"]["summary"]["passed"] == len(CASES)


if __name__ == "__main__":
    main()
