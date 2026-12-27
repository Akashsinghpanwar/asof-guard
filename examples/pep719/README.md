# PEP 719: testing an archived release schedule

[Read the step-by-step developer tutorial](tutorial.md) for the two-clock
testing pattern and how to adapt it to an existing RAG pipeline. The
[portable JSONL evaluation files](dataset/README.md) separate test inputs
from gold labels for other evaluation harnesses.

This small, real-source fixture uses five consecutive revisions of [PEP 719:
Python 3.13 release schedule](https://peps.python.org/pep-0719/) between August
1 and October 9, 2024. Thomas Wouters is the PEP author. Each pinned revision
states that the document is public domain or CC0-1.0, whichever is more
permissive. Only three extracted facts, commit identifiers, timestamps, source
links and file hashes are redistributed here.

| Recorded UTC commit day | Beta 1 date | Final date | Final date status |
|---|---|---|---|
| 2024-08-01 | 2024-05-08 | 2024-10-01 | expected |
| 2024-09-07 | 2024-05-08 | 2024-10-01 | expected |
| 2024-09-28 | 2024-05-08 | 2024-10-07 | expected |
| 2024-10-01 | 2024-05-08 | 2024-10-07 | expected |
| 2024-10-09 | 2024-05-08 | 2024-10-07 | actual |

Source: [pinned snapshot provenance](snapshots.json). The immutable
URLs and SHA-256 hashes allow independent verification of each source.

## Clock semantics and limitations

- Knowledge time is the UTC **repository committer day**, not an assertion
  of the exact first-publication time, when a developer learned the news,
  or when the PEP website was regenerated. Calendar-day granularity means
  this is an end-of-day archive convention.
- The effective interval is a deliberately fixed **fixture scope**: the
  Python 3.13 development period from 2023-05-22 through 2024-10-07 inclusive.
  It is not a separate real-world policy validity interval. This example
  illustrates the revision/knowledge clock; the synthetic refund example
  exercises independent changes in both clocks.
- Knowledge intervals are closed at the next selected revision's recorded
  day. The fixture ends on 2024-10-10 exclusive by design, not because the
  PEP expired. An out-of-scope query abstains. Earlier/later revisions,
  other documents and other facts are excluded.
- A source ID identifies a single fact extracted from one pinned revision.
  Correct values repeated by later revisions are intentionally retained.
  The final date's status distinguishes an expected date from an actual
  date even when the date value is unchanged.

## Run the example

From the repository root:

```sh
python -m asof_guard check examples/pep719/corpus.json examples/pep719/query.json examples/pep719/wrong.json
# exit 1: correct beta date, future citation

python -m asof_guard check examples/pep719/corpus.json examples/pep719/query.json examples/pep719/correct.json
# exit 0: correct beta date and eligible September 7 revision

python -m asof_guard cases examples/pep719/corpus.json > pep719-cases.json
```

For example, a query scoped to 2024-09-15 asks about the beta date using
only snapshots recorded by 2024-09-15. The May 8 beta date is already stated
in the September 7 revision. Citing the October 9 revision gives that same
value, but fails the temporal evidence contract.

These are curated archival examples, not a model benchmark, proof of real-world
publication time, or comprehensive source truth. Keep your own source
manifest independent of the model.

Optional source verification (requests only pinned public PEP files, no
model or credentials): `python -m examples.pep719.verify_sources`.

## Replay the failure across the full fixture

The [replay script](replay.py) uses the same pinned archival snapshots as
candidate retrieval data. It passes only query fields to the retriever and
the resulting structured answer to AsOf Guard. It never passes the
fixture's expected answer to retrieval.

```sh
python -m examples.pep719.replay --mode latest > pep-latest.json
python -m asof_guard suite examples/pep719/corpus.json pep-latest.json --require-complete
# exit 1

python -m examples.pep719.replay --mode as-of > pep-asof.json
python -m asof_guard suite examples/pep719/corpus.json pep-asof.json --require-complete
# exit 0
```

| Archive retrieval policy | Value checks passed | Evidence checks passed | Full checks passed |
|---|---:|---:|---:|
| Latest revision, ignoring knowledge cutoff | 96/132 | 72/132 | 72/132 |
| Latest eligible revision within archive scope | 132/132 | 132/132 | 132/132 |

24 cases pass the value check but fail the evidence check under the latest
revision policy. The counts include abstention cases, not just answered
queries. The strict candidate also abstains outside the documented knowledge
window. All 132 generated cases were captured by both candidates; the failures
are not missing-case artifacts. This is a deterministic archive lookup
experiment, not an LLM or general RAG benchmark. The fixed effective scope
and recorded-commit-day caveats above still apply.

### Put the regression into GitHub Actions

For a repository containing this example, after checkout and Python setup:

```yaml
- run: python -m examples.pep719.replay --mode as-of > pep-asof.json
- uses: Akashsinghpanwar/asof-guard@291c1281543d372da00f3e67bb80bdb73155ee06
  with:
    corpus: examples/pep719/corpus.json
    observations: pep-asof.json
    report: pep-report.xml
```

The action is pinned to the verified composite-action commit; the
initial v0.1.0 tag predates this integration. Switch the capture command to
`--mode latest` to reproduce a failing CI gate. For your own pipeline,
substitute actual versioned facts and emitted source IDs in the capture
step, not expected answers copied from the corpus.
