# Convert complete dated snapshots into a two-clock corpus (development)

If your versioned document index exports full fact manifests every time
a new edition becomes available, you do not need to calculate every
knowledge interval by hand. Supply the independently verified availability
day for each whole snapshot and explicit effective intervals for its facts.

```json
[
  {"known_on":"2026-01-05","records":[
    {"source_id":"refund-old","fact":"refund_days","value":30,
     "effective_from":"2026-01-01"}]},
  {"known_on":"2026-03-15","records":[
    {"source_id":"refund-corrected","fact":"refund_days","value":30,
     "effective_from":"2026-01-01"}]}
]
```

Save this synthetic example as `snapshots.json`:

```sh
asof-guard import-snapshots snapshots.json > corpus.json
asof-guard audit corpus.json
asof-guard cases corpus.json --queries-only > queries.json
```

Python: `import_snapshots(snapshots)` returns an immutable `Corpus`.

The old source has knowledge interval [January 5, March 15); the correction
starts March 15. Both state 30 days. A February 10 effective/knowledge query
must cite the old source even though the value is unchanged. The importer
does not infer effective intervals, available publication dates or facts
from prose, Git timestamps or model output.

## Inputs you must verify

- Snapshots are **complete known evidence sets**, not incremental updates,
  pages or partial exports. Dates are strictly increasing calendar days.
  Resolve intraday ordering explicitly before using a day-granularity corpus.
- Each row has a unique immutable source ID per fact version. Repeating
  identical normalized content with the same ID keeps its original
  `known_from`. Changing value or effective bounds requires a new ID, even
  when the value stays the same but the underlying edition changes.
- An absent source ID ends its knowledge interval on that snapshot day.
  A retired source ID cannot reappear; use a new availability/version ID.
  Historical terms that remain known should remain in the snapshot with
  their explicit effective end, not be removed merely because they expired.
- Before the first snapshot the evaluator has no eligible evidence in this
  corpus. The last snapshot remains open-ended until a later complete
  snapshot changes it. An explicit empty snapshot closes all active IDs.
  Do not treat a bounded archive as evidence of real-world nonexistence
  outside the covered window.
- Keep the source archive, extraction logic, date provenance and original
  inputs independently. Run `audit --require-unambiguous` when your intended
  knowledge base should have only one eligible source per query.

Unknown fields, duplicate IDs, invalid dates and reused changed/retired
IDs abort the entire import. No partial corpus is emitted by the CLI.

## Verification on existing archive

The regression reconstructs the existing 15-record PEP 719 fixture from
its five snapshot days and the explicit empty terminal snapshot on
October 10 (the fixture's end of scope, not a claim the PEP disappeared).
It reproduces the exact corpus SHA-256, all 132 boundary query IDs, and
the original 132/132 corrected versus 72/132 latest-only scripted replay.
This is a round-trip test against the existing archive, not independent
source validation or new model-accuracy evidence.

```sh
python -m unittest discover -s tests -p test_snapshots.py -v
```

## Same document URL, changed bytes, and rollback

A stable URL alone cannot identify a specific version. A document may be
edited in place without changing its extracted scalar or modified-date
metadata. Keep the original bytes (or a trusted hash of them) and an
independently observed availability episode. Do not use a guessed modified
date as an effective date or backdate knowledge to before your snapshots.

The small synthetic [source identity replay](snapshot_identity_demo.py)
uses unchanged 30-day refund values, an edit to the source text, and a
rollback to the original bytes:

```sh
python -m examples.snapshot_identity_demo
```

| ID scheme / scripted citation | Value/status matches | Strict matches |
| --- | ---: | ---: |
| Mutable logical ID, naive manifest | 9/9 | 9/9 |
| Latest availability ID, versioned manifest | 9/9 | 4/9 |
| Correct availability ID, versioned manifest | 9/9 | 9/9 |

The naive manifest's 9/9 does **not** establish version fidelity: it has
collapsed three availability episodes into one row. A hash alone also
fails when the original bytes reappear after retirement: the importer
refuses reusing that retired ID. The replay combines the logical source,
raw-byte SHA-256 and first observed day of an uninterrupted availability
episode. Keep source and fact identities distinct in real multi-fact
ingestion, and version the extraction contract too. Independently supplied
effective and knowledge dates are required; missing either is refused.

This demonstrates identity design with controlled observations, not a
crawler, source authentication, an LLM evaluation, or a claim that a
first-observed date proves the actual publication date. An edit between
observations can still go unseen. It cannot establish truth or full
historical coverage from incomplete snapshots.
