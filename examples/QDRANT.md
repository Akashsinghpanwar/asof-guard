# Evaluate a versioned vector index with Qdrant

The same answer value may appear in two document revisions. A vector
search that only filters the effective date can select a revision
published after the requested knowledge cutoff. Fix the filter and
regression-test both the returned value and the actual source ID.

This [working example](qdrant_demo.py) uses the real Qdrant Python SDK
in local in-memory mode. No server, API key, embedding model or model
calls are needed. It upserts all fixture records as points and issues
actual vector queries with payload filters. The vectors are intentionally
one-dimensional, with dot-product scores favoring newer knowledge dates:
this isolates version eligibility rather than measuring embedding quality.

## Reproduce

From the latest development checkout in a fresh Python 3.12 environment:

```sh
python -m pip install 'qdrant-client==1.21.0' .
python -m examples.qdrant_demo --mode effective-only > bad.json
asof-guard suite examples/corpus.json bad.json --require-complete
# exit 1: 15/36 full passes, 27/36 correct values
python -m examples.qdrant_demo --mode as-of > good.json
asof-guard suite examples/corpus.json good.json --require-complete
# exit 0: 36/36 full passes
asof-guard compare examples/corpus.json bad.json good.json
# exit 0: no newly failing value or evidence dimensions
```

Replay the archived data by using
`--corpus examples/pep719/corpus.json` for capture and the same path
for grading.

| Fixture | Effective-only full passes | Both dates full passes |
| --- | ---: | ---: |
| Synthetic policy | 15/36 | 36/36 |
| Archived PEP 719 | 72/132 | 132/132 |

These are actual SDK queries over the controlled source snapshots, not
production vector search, approximate-nearest-neighbor recall, latency,
or LLM accuracy numbers.

## The filter

Store typed integer calendar-day ordinals, not lexicographic date strings,
in the effective and knowledge interval fields. Encode an unbounded end
as one day beyond the largest Python calendar date. The corrected filter
requires the expected fact scope and both half-open intervals:

```text
fact = query.fact
effective_from <= effective_on < effective_to
known_from     <= known_on     < known_to
```

Apply these conditions before the search limit. In this one-fact-per-query
fixture, two eligible hits are ambiguous, so the corrected retriever
asks for up to two and abstains if the result is not unique. A real
application with multi-chunk documents will need its own version-level
deduplication, authorization, recall, score thresholds and ambiguity rules.
Use appropriate payload indexes in a deployed Qdrant collection. Test the
actual backend and index settings; local mode is not a production server
or an ANN performance benchmark.

References: [Qdrant payload types](https://qdrant.tech/documentation/concepts/payload/),
[filtering](https://qdrant.tech/documentation/search/filtering/),
[local Python example](https://qdrant.tech/documentation/tutorials-basics/search-beginners-local/).

## Check what actually reached the model

Filtering the vector search is necessary but does not prove what went into
the candidate's input. A later transformation can drop the source ID, or
the input might contain an ineligible edition while a scripted answer
independently cites the right one.

The [context replay](qdrant_context_demo.py) uses actual Qdrant hits,
serializes model-facing evidence cards, extracts IDs from the serialized
cards, and captures them with the independent response using
`capture_context_suite`. It runs the same fixed scripted correct responses
in all three conditions.

```sh
python -m examples.qdrant_context_demo --mode as-of > good-report.json
# exit 0
python -m examples.qdrant_context_demo --mode effective-only > bad-report.json
# exit 1: eligible citations missing from retrieved context
python -m examples.qdrant_context_demo --mode drop-ids > lost-report.json
# exit 1: correct retrieval, IDs removed during serialization
```

For the archive, add `--corpus examples/pep719/corpus.json`.

| Fixture | Ordinary answer gate (all modes) | Effective-only context | Both dates, IDs removed | Both dates, IDs preserved |
| --- | ---: | ---: | ---: | ---: |
| Synthetic | 36/36 | 20/36 | 11/36 | 36/36 |
| Archived PEP 719 | 132/132 | 84/132 | 78/132 | 132/132 |

The ID-removal condition still passes legitimate abstentions that require
no citations. The three conditions are deliberately scripted
counterfactuals, not observed model behavior, accuracy, or production
Qdrant performance. The invariant is exact membership, not content
entailment, data authorization or proof that the candidate used the card.

To reuse the captured pair in existing CI, use the Python entry point
and serialize each file separately:

```python
import json
from pathlib import Path
from examples.qdrant_context_demo import capture

rows = json.loads(Path("examples/corpus.json").read_text())
observations, contexts = capture(rows, mode="as-of")
Path("observations.json").write_text(json.dumps(observations))
Path("contexts.json").write_text(json.dumps(contexts))
```

```sh
asof-guard context-suite examples/corpus.json observations.json contexts.json --format junit > report.xml
```

Use your own authorized retrieval, serialization and model response in
production, and capture context from the actual model input rather than
the index payload alone. See [context gate limits and CI usage](CONTEXT.md).

## Multi-chunk documents: group before limiting (development)

A production index may store several chunks for the same document version.
Counting the top two *chunks* as two eligible revisions creates false
ambiguity. Deduplicating just those two hits is also unsafe: both could
belong to one revision while a distinct overlapping revision ranks third
or lower.

The [chunked replay](qdrant_chunks_demo.py) uses the real local-mode SDK
with three synthetic chunks per source ID. It applies both half-open
date filters, then queries distinct source-version groups:

```python
groups = client.query_points_groups(
    collection_name="versioned_facts", query=[1.0],
    group_by="source_id", group_size=1, limit=2,
    query_filter=both_date_filters, with_payload=True,
).groups
# In this one-fact-per-query fixture: return evidence only for one group.
```

The grouping unit is an immutable **version** ID, not a document title,
current document ID, or chunk ID. All chunks for a version must have
consistent metadata. The tests also introduce a different overlapping
version with a lower score: naive top-two deduplication selects the
higher-ranked revision, while grouping finds two versions and abstains.

```sh
python -m examples.qdrant_chunks_demo --mode raw-top-two
# exit 1: 11/36 full passes
python -m examples.qdrant_chunks_demo --mode grouped
# exit 0: 36/36 full passes
python -m examples.qdrant_chunks_demo --mode grouped --corpus examples/pep719/corpus.json
# exit 0: 132/132 full passes
```

| Fixture | Raw top-two chunks | Version groups |
| --- | ---: | ---: |
| Synthetic policy | 11/36 | 36/36 |
| Archived PEP 719 | 78/132 | 132/132 |

The baseline abstains on every answerable query because it sees duplicate
chunks. Legitimate no-evidence abstentions still pass. These exact scores
come from controlled local SDK fixtures, not a claim about general RAG
accuracy. Grouped approximate search in a deployed index does not prove
that every eligible version was retrieved. Use separately verified
manifest/metadata checks and production query settings to establish
completeness; audit chunk metadata, permissions, and ranking independently.
