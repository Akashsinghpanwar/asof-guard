# Separate external candidate runs from gold labels

Use the latest development checkout, not the initial alpha tag. If you
checked out the pinned README revision, first run `git switch main` in
a clean clone.

```sh
python -m asof_guard cases examples/corpus.json --queries-only > queries.json
```

The query-only file has the same ordered boundary case IDs and corpus digest
as the normal evaluator matrix, but never generates expected values,
citations or labels. It is intended for a separate read-only application
runner. Example shape:

```json
{
  "corpus_sha256": "<trusted corpus digest>",
  "cases": [
    {"case_id": "<stable query ID>", "query": {
      "fact": "refund_days", "effective_on": "2026-01-01", "known_on": "2026-03-14"
    }}
  ]
}
```

In your candidate process, send only the query to your own application.
Capture actual structured responses with emitted source IDs, **not** IDs
looked up from the reference labels. An executable offline example uses the
included toy retrieval implementation (replace `retrieve` with your read-only
pipeline):

```python
import json
from pathlib import Path
from examples.retrieval_demo import retrieve

batch = json.loads(Path("queries.json").read_text())
rows = json.loads(Path("examples/corpus.json").read_text())
observations = [
    {**case, "response": retrieve(rows, case["query"], point_in_time=True)}
    for case in batch["cases"]
]
Path("observations.json").write_text(json.dumps({
    "corpus_sha256": batch["corpus_sha256"],
    "observations": observations
}))
```

Return to the evaluator with the independently trusted reference corpus.
Enforce the entire matrix, including absent cases:

```sh
python -m asof_guard suite examples/corpus.json observations.json --require-complete
```

The corrected synthetic retriever passes all 36 queries. In your own
system, an externally stored query file makes label exposure less likely,
but does not prevent leakage through retrieval or orchestration; audit
those boundaries separately. Do not distribute private evaluator inputs
without authorization. No corpus values are included in the query-only
file, although fact names and dates are intentionally included.

Python developers can use `corpus.query_cases()`. The synchronous and
async capture adapters also avoid calculating gold before application
callbacks. Complete-coverage grading now computes only the expected
query IDs for its coverage preflight, then grades actual observations.
`corpus.cases()` and default CLI behavior still emit the full labelled
matrix for backward compatibility.

## Join asynchronous or external batch results

When a query runner returns responses in a different order, you do not
need it to repeat the query fields. Export one JSON object per line with
exactly these fields:

```json
{"corpus_sha256":"<digest copied from candidate query export>","case_id":"<case ID copied from query>","response":{"status":"answer","value":30,"source_ids":["refund-v1"]}}
```

On the evaluator, use the original trusted corpus to reconstruct the queries:

```sh
python -m asof_guard assemble examples/corpus.json responses.jsonl > observations.json
python -m asof_guard suite examples/corpus.json observations.json --require-complete
```

The development command `assemble` (Python: `assemble_batch(corpus, lines)`)
accepts unordered output and rejects stale corpus digests, unknown or duplicate
case IDs, candidate-supplied query fields, malformed responses and duplicate
JSON keys. It produces no partial output on malformed input. It does **not**
invent missing responses or decide whether the returned evidence is correct.
An empty or incomplete result file can be assembled, but the required
complete-suite command exits 1 and reports missing cases. Use both commands
in CI, with shell error handling, and match the `--limit` values if needed.

Reproduce a shuffled, independent offline candidate run (no model or network):

```sh
python -m asof_guard cases examples/corpus.json --queries-only > queries.json
python - <<'PY'
import json
from pathlib import Path
from examples.retrieval_demo import retrieve
batch = json.loads(Path("queries.json").read_text())
records = json.loads(Path("examples/corpus.json").read_text())
with Path("responses.jsonl").open("w") as out:
    for case in reversed(batch["cases"]):
        row = {"corpus_sha256": batch["corpus_sha256"],
               "case_id": case["case_id"],
               "response": retrieve(records, case["query"], point_in_time=True)}
        out.write(json.dumps(row) + "\n")
PY
python -m asof_guard assemble examples/corpus.json responses.jsonl > observations.json
python -m asof_guard suite examples/corpus.json observations.json --require-complete --format markdown
```

A digest detects snapshot mismatches but is not an authentication mechanism:
an untrusted candidate can copy IDs or report fabricated outputs, so maintain
independent capture controls. For a public PEP 719 dataset runner, carry
the dataset's `corpus_sha256` and `case_id` through the same JSONL pipeline.

## Resume an interrupted external batch (development)

If a read-only candidate run stops after producing valid JSONL responses for
only some cases, export the missing query IDs instead of paying for or
rerunning the entire batch:

```sh
asof-guard pending corpus.json partial.jsonl > remaining-queries.json
# Run the same candidate/configuration only on remaining-queries.json.
# Save those actual responses to resumed.jsonl (same JSONL schema).
cat partial.jsonl resumed.jsonl > combined.jsonl
asof-guard assemble corpus.json combined.jsonl > observations.json
asof-guard suite corpus.json observations.json --require-complete
```

The `pending` command and Python `pending_batch_queries(corpus, lines)`
share assembly's strict input validation. Invalid, stale or duplicate records
abort rather than silently disappearing. The remaining query export has the
same query-only format as the initial export; no answer keys or grades.
An empty `cases` list means every response ID is present, **not** that
the responses are correct. Never retry incorrect but valid responses just
to improve a score. Retain them and apply the independent complete-suite gate.

Keep the original corpus, candidate model/configuration, retrieval snapshot
and query plan fixed. When using `--plan original-plan.json`, pass it to
all three commands; do not use the smaller remaining export as the grading
scope. The corpus digest does not authenticate candidate configuration.

The archived PEP 719 regression simulates an interrupted run after 100 of
132 responses. Only 32 remaining queries are exported, no oracle decisions
are generated, and the merged result equals the original complete capture.
That is 100 fewer repeat requests in this scripted example, not a measured
provider savings or an LLM accuracy claim.

## Import independently logged context IDs with a run binding (development)

For external workers or trace export pipelines, the answer JSONL and the
actual input-context JSONL may arrive separately and in different orders.
Assign one new evaluator-owned 32-character lowercase hexadecimal
`capture_id` (for example `uuid.uuid4().hex`) **before** running the
application; carry it through both acquisition paths and every row.

The answer row is the usual response envelope with the extra `capture_id`:

```json
{"corpus_sha256":"<trusted digest>","capture_id":"<original opaque capture ID>","case_id":"<original case ID>","response":{"status":"answer","value":30,"source_ids":["refund-v1"]}}
```

The independently recorded actual model input row contains IDs, not raw
document text or an answer:

```json
{"corpus_sha256":"<trusted digest>","capture_id":"<original opaque capture ID>","case_id":"<original case ID>","source_ids":["refund-v1"]}
```

Deduplicate visible source IDs at actual acquisition, after retrieval,
reranking, projection and serialization. An empty `source_ids` array is
a recorded empty context; a missing row is missing evidence capture. Do not
reconstruct it from the emitted citations or gold labels. Unknown and
not-yet-known IDs remain in the assembled context and can fail the strict
knowledge gate.

```sh
# CAPTURE_ID is the original ID saved by your evaluation runner.
asof-guard assemble corpus.json responses.jsonl --capture-id "$CAPTURE_ID" > observations.json
asof-guard assemble-context corpus.json context.jsonl --capture-id "$CAPTURE_ID" > contexts.json
asof-guard context-suite corpus.json observations.json contexts.json --require-capture-id --require-known-context --format markdown
```

The tagged `assemble` and `assemble-context` commands require the matching
acquisition-time ID and trusted corpus digest on every row, reject duplicate
or unexpected cases/invalid rows, and emit ordered artifacts with that same
ID. Neither invents missing rows. Malformed or mixed-run input exits 2 and
writes no report to stdout. Valid incomplete exports assemble but fail the
coverage gate. Tagged diagnostics identify the bad line without echoing its
contents. Existing untagged `assemble` remains compatible; it never strips
an existing row's capture ID.

Use the same original `--plan` (if applicable) and `--limit` on both imports
and the grading command. Python equivalents:
`assemble_batch(corpus, response_lines, capture_id=run_id)` and
`assemble_context_batch(corpus, context_lines, capture_id=run_id)`.
When resuming unexecuted queries, `pending ... --capture-id "$CAPTURE_ID"`
also validates every existing answer row and returns an ordinary query-only
file; retain the ID separately. Do not re-run a context-only capture later
and assign it an earlier ID, or retag rows from two different executions.
These consistency checks do not authenticate the runner, prove provenance,
or verify actual model input independently of your instrumentation.

Reproduce the shuffled independent exports on both frozen fixtures, plus
missing/unknown context, exact custom scope and mixed-run refusals:

```sh
python -m unittest discover -s tests -p test_context_batch.py -v
```
