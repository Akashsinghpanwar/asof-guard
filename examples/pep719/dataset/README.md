# PEP 719 point-in-time evidence evaluation files

Portable test fixtures for evaluating whether an application cites the eligible
document revision, not merely whether it returns the same scalar value.

- [queries.jsonl](queries.jsonl): 132 query-only rows (no expected answers).
- [labels.jsonl](labels.jsonl): 132 separate gold rows, keyed by the same
  `case_id` and `corpus_sha256`.
- [queries.parquet](queries.parquet) and [labels.parquet](labels.parquet):
  the same rows in typed Parquet; calendar days are explicitly strings.
- [corpus.json](../corpus.json): 15 independently maintained fact-version
  records. [snapshots.json](../snapshots.json) contains pinned source URLs,
  extracted factual values and original-file hashes.

The case set contains 54 answerable and 78 expected-abstention queries.
Repeated answers and near-boundary queries are intentional. Use it for a
regression smoke test; do not use gold answers as prompt inputs. This is
one small public archive, **not** an independent training/test split,
general-purpose RAG accuracy benchmark, or proof of first-publication time.

## Schema

| Query column | Description |
|---|---|
| corpus_sha256 | Digest of canonical reference manifest |
| case_id | Digest of the normalized query |
| fact | One of three extracted PEP facts |
| effective_on | Calendar day in fixture's effective scope |
| known_on | Archive knowledge cutoff day |

| Gold column | Description |
|---|---|
| corpus_sha256, case_id | Join identity; both must match |
| expected_status | answer or abstain |
| expected_reason | Eligible source or abstention reason |
| expected_value | String (or null when abstaining) |
| expected_source_ids | Exact eligible fact-version ID list |

Don't pass the labels or their join to your retrieval/generation callback.
For evaluation, capture each actual response with its original query and
case ID, then run AsOf Guard's strict coverage grader on the trusted corpus.
See the [archive replay](../README.md#replay-the-failure-across-the-full-fixture)
and [developer tutorial](../tutorial.md).

## Download the pinned Hugging Face files

[Try the archive interactively on Hugging Face](https://huggingface.co/spaces/akash018/asof-guard-playground)
or [browse the dataset](https://huggingface.co/datasets/akash018/asof-guard-pep719).
Choose **Real PEP 719 archive** in the playground.

Save [fetch_hf.py](../fetch_hf.py) using GitHub's raw/download control.
No checkout, account, package installation or API key is needed (Python
3.10+). The script downloads from the immutable dataset revision and checks
each file's exact size and SHA-256 before writing a new directory:

```sh
python fetch_hf.py query-inputs
python fetch_hf.py evaluator-only --kind evaluator
```

The first command saves only query JSONL and Parquet; the second saves the
trusted corpus and separate labels. Keep evaluator files outside the
candidate's prompt. The script refuses existing output directories and does
not write anything if a downloaded file fails verification. This performs
an explicit public dataset download, not a model call.

## Load with Python

No additional dependency is needed.

```python
import json
from pathlib import Path

folder = Path("examples/pep719/dataset")
queries = [json.loads(line) for line in (folder / "queries.jsonl").read_text().splitlines()]
for row in queries:
    query = {key: row[key] for key in ("fact", "effective_on", "known_on")}
    # response = your_read_only_app(query)
    # Keep query, case_id and the actual response for grading.
```

For a separate offline audit in pandas, preserve date strings explicitly:

```python
import pandas as pd

queries = pd.read_json(folder / "queries.jsonl", lines=True, convert_dates=False, dtype=False)
gold = pd.read_json(folder / "labels.jsonl", lines=True, convert_dates=False, dtype=False)
audit = queries.merge(gold, on=["corpus_sha256", "case_id"], validate="one_to_one")
assert len(audit) == 132
```

## Load locally into Hugging Face Datasets

In a fresh environment, install `datasets==5.2.0`. Parse the JSONL first
to preserve exact calendar-day strings and then create the dataset:

```python
import json
from datasets import Dataset

query_dataset = Dataset.from_list([
    json.loads(line) for line in (folder / "queries.jsonl").read_text().splitlines()
])
assert len(query_dataset) == 132
```

This is a local dataset, not an upload or a model call. The loader test
round-trips every query and gold row exactly with the pinned library. In
our local check, the generic JSON loader converted calendar dates to
timestamp strings even with requested string features, invalidating the
case IDs. Parsing each JSON line before `Dataset.from_list` avoids that.
Keep labels in a separate local dataset for evaluation.

## Load typed Parquet without date inference

The public dataset viewer originally inferred two query dates as timestamps.
The typed Parquet files preserve the exact date strings used to compute case
IDs. They contain the identical rows as the JSONL, with no additional data.

```python
from datasets import Dataset

queries = Dataset.from_parquet(str(folder / "queries.parquet"))
assert len(queries) == 132
```

Keep `labels.parquet` separate for evaluation. The tests compare all Parquet
rows to the canonical JSONL and verify each query ID.

## Regenerate

From the repository root:

```sh
python -m examples.pep719.export_dataset --kind queries > queries.jsonl
python -m examples.pep719.export_dataset --kind labels > labels.jsonl
python -m unittest discover -s tests -p test_pep_dataset.py -v
# Optional typed Parquet export (write to new paths):
python -m pip install pyarrow==25.0.1
python -m examples.pep719.export_parquet --kind queries --output queries.parquet
python -m examples.pep719.export_parquet --kind labels --output labels.parquet
```

The checked-in JSONL files are deterministic exports, not newly collected
observations. The tests compare their bytes, validate identities and rerun
both archive retrieval policies with the query-only file.

## Source and scope

Original source: [PEP 719, Python 3.13 Release Schedule](https://peps.python.org/pep-0719/),
authored by Thomas Wouters. The five pinned source revisions each declare
public domain or CC0-1.0, whichever is more permissive. The exact revision
links and SHA-256 hashes are provided in [snapshots.json](../snapshots.json).
The original AsOf Guard exporter and tests are MIT-licensed with the rest of
the project. No private corpus or unpublished research is included.

Archive time is UTC repository committer day, not independently verified
first-publication time. Effective scope is deliberately fixed at
`[2023-05-22, 2024-10-08)`; knowledge scope is `[2024-08-01, 2024-10-10)`.
These conventions and limitations are described in the
[fixture documentation](../README.md#clock-semantics-and-limitations).

The public [Hugging Face dataset](https://huggingface.co/datasets/akash018/asof-guard-pep719)
mirrors the same source fixture. The initial JSONL files are also retained here.
No paid service or model evaluation is required.
