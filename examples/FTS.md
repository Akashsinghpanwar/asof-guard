# A correct cutoff filter in the wrong place still loses answers

A RAG system can prevent future citations yet silently miss answerable
questions. Consider a refund-policy lookup as of 10 February. Both the
original and a later correction contain "30 days" and have the same
lexical label. If the retriever takes only the newest top result and then
rejects it because it was not yet known, it returns no answer even when
the original eligible document is available.

```text
Rank with cutoff applied afterward
  top 1: refund-v1-closed (known March 15) -> reject -> ABSTAIN (wrong)
  excluded: refund-v1 (known December 1, eligible)

Filter eligible versions before ranking
  refund-v1 (known December 1, eligible) -> 30 days + refund-v1 (pass)
```

This local example uses real SQLite FTS5 and BM25 on a controlled lexical
index of fact labels. It compares two SQL retrieval paths on the same
frozen source snapshot. Both use the effective-date interval and a known
fact scope. Every version of a fact has identical indexed text; ties favor
newer revisions. The postfilter baseline ranks and limits to one hit before
checking the knowledge interval. The corrected path applies that interval
in SQL before LIMIT, and checks up to two rows to detect ambiguity.

## Reproduce

Use the latest development checkout and Python whose SQLite build includes
FTS5. No model, network, vector database or additional package is required.

```sh
python -m examples.fts_demo --mode postfilter > post.json
python -m asof_guard suite examples/corpus.json post.json --require-complete --format markdown
# exit 1, 20/36 full passes
python -m examples.fts_demo --mode prefilter > pre.json
python -m asof_guard suite examples/corpus.json pre.json --require-complete --format markdown
# exit 0, 36/36 full passes

python -m examples.fts_demo --corpus examples/pep719/corpus.json --mode postfilter > archive-post.json
python -m examples.fts_demo --corpus examples/pep719/corpus.json --mode prefilter > archive-pre.json
python -m asof_guard suite examples/pep719/corpus.json archive-post.json --require-complete --format markdown
# exit 1, 84/132 full passes
python -m asof_guard suite examples/pep719/corpus.json archive-pre.json --require-complete --format markdown
# exit 0, 132/132 full passes
python -m asof_guard compare examples/pep719/corpus.json archive-post.json archive-pre.json
# exit 0
```

| Fixture | Postfilter full passes | Prefilter full passes | Postfilter false abstentions |
| --- | ---: | ---: | ---: |
| Synthetic refund policy | 20/36 | 36/36 | 16 |
| Archived PEP 719 | 84/132 | 132/132 | 48 |

All postfilter failures in these controlled fixtures are false abstentions,
not future citations. The tests verify correct answer, actual emitted
citation ID, and complete query coverage, independently of the retrieval
callback. The corrected path also abstains if multiple revisions are
eligible rather than silently resolving conflicting provenance by ranking.

The [implementation](fts_demo.py) intentionally indexes only labels and
uses known fact scope, not arbitrary natural-language passages. It is a
diagnostic demonstration of top-k starvation and not a general BM25
quality, vector-search performance, model accuracy or latency benchmark.
Real retrieval systems may use metadata prefilters, larger candidate sets,
or another strategy with explicit recall and ambiguity tests; verify your
actual backend's behavior on trusted version-boundary fixtures.
