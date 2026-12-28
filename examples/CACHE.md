# Correct historical retrieval, wrong cached answer

A cache key that omits the knowledge cutoff can leak a newer revision into
an earlier query even when the underlying retriever filters both dates
correctly. The two queries below ask about the same effective date:

```text
Warm cache: effective Feb 10, known Mar 15
  30 days · refund-v1-closed        (eligible)
Read cache: effective Feb 10, known Feb 10
  30 days · refund-v1-closed        (FUTURE_KNOWLEDGE)
Expected:   30 days · refund-v1
```

A value assertion passes; the citation assertion fails. A cache can also
carry an earlier abstention into a later answerable query.

The [offline example](cache_demo.py) uses the same correct two-clock
retriever in both conditions. It stores actual responses in a Python
dictionary keyed by either `(fact, effective_on)` or
`(fact, effective_on, known_on)`, on a fixed corpus snapshot. The cache is
warmed from query-only boundary cases, sorted oldest or newest cutoff first.
The evaluator receives the complete subsequent replay with no changed queries
and grades against the independently constructed corpus.

## Reproduce

From the latest development checkout:

```sh
python -m examples.cache_demo --key effective-only --warm newest > bad.json
python -m asof_guard suite examples/corpus.json bad.json --require-complete --format markdown
# exit 1, 15/36 full passes
python -m examples.cache_demo --key both-dates --warm newest > good.json
python -m asof_guard suite examples/corpus.json good.json --require-complete --format markdown
# exit 0, 36/36 full passes
```

Change `--warm newest` to `--warm oldest` or use
`--corpus examples/pep719/corpus.json` and grade that same corpus.

| Fixture | Key | Oldest-first | Newest-first |
| --- | --- | ---: | ---: |
| Synthetic refund policy | Effective only | 11/36 | 15/36 |
| Synthetic refund policy | Both dates | 36/36 | 36/36 |
| Archived PEP 719 | Effective only | 78/132 | 78/132 |
| Archived PEP 719 | Both dates | 132/132 | 132/132 |

On the synthetic newest-first run, 27/36 values pass but 21 cases carry
future evidence. On the archived fixture, warming either way with the
incomplete key reuses abstentions for all 54 answerable cases: the oldest
and newest boundary cutoffs fall outside the eligible windows. These are
specific scripted stress tests, not real-world cache hit rates, model
accuracy or production latency measurements.

In production, both dates alone are **not** a sufficient universal key:
include corpus/version snapshot, access scope or tenant, query identity,
retrieval configuration and relevant model/prompt versions, and invalidate
on policy or data changes. Never use this demo as an authorization layer.
Test cold caches, warm caches and realistic interleavings in your own system.
