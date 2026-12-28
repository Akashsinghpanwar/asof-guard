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
