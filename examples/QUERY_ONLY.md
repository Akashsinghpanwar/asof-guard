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
