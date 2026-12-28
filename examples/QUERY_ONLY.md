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
