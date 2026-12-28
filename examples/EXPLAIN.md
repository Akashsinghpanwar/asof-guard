# Debug the exact document revision behind a failed RAG answer

A failing suite gives issue codes and an expected decision, but a developer
may need to see *which* emitted source ID missed the effective or knowledge
interval, especially with multiple citations.

From the latest development checkout:

```sh
python -m asof_guard explain examples/corpus.json examples/query.json examples/wrong.json
# Exit 1
```

```text
Fact: "refund_days"
Effective on: 2026-02-10 | Known on: 2026-02-10
Value: PASS | Evidence: FAIL
Expected decision: ELIGIBLE_SOURCE
Expected source IDs: ["refund-v1"]
Observed status: answer
Overall issues: CITATION_MISMATCH, FUTURE_KNOWLEDGE, NOT_YET_EFFECTIVE

Citation: "refund-v2"
  Eligibility: FUTURE_KNOWLEDGE, NOT_YET_EFFECTIVE
  Fact: "refund_days"
  Effective interval: [2026-04-01, unbounded)
  Knowledge interval: [2026-03-15, 2026-06-01)
```

The ordinary evaluator grade is unchanged. The debugger looks up actual
emitted IDs in the trusted corpus, preserves duplicate occurrences and
reports unknown IDs without inventing metadata. For a known record with a
different fact, it reports wrong-fact rather than treating it as evidence
of the requested fact. The displayed intervals are half-open: start
inclusive, end exclusive, with an unbounded end explicitly marked.

Use `--format json` or `explain_response(corpus, query, observed)` to
get the same grade, corpus digest, query ID and per-citation details in
structured form. A malformed input exits 2, an ordinary grade failure
exits 1, and a passing grade exits 0, as with `check`.

An individually eligible citation does not guarantee that the response
passes: extra or duplicate IDs, ambiguity in the trusted corpus, an
incorrect scalar value or citations attached to an abstention can still
fail. For abstentions the debugger may show metadata about any IDs emitted,
but the overall grade remains authoritative. It does not prove that the
retriever accessed the claimed source or that a document is authentic.

This is an evaluator-side **local debugging** report. It exposes fact
identifiers, dates, citation IDs and an expected scalar in JSON; never
send it to a candidate model or publish it without review. Use the existing
aggregate Markdown or JUnit outputs for CI where raw identifiers and
values should not be shown.
