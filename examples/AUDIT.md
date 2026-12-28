# Audit the trusted reference before calling an AI pipeline

An overlapping version manifest can produce an ambiguous expected answer
even if both records contain the same value. Detect those conflicts and
count the exact generated query matrix before spending money on application
calls. This is an evaluator-side audit, not a candidate evaluation.

Use the latest development checkout (the original alpha does not include
this command):

```sh
python -m asof_guard audit examples/corpus.json --require-unambiguous
python -m asof_guard audit examples/pep719/corpus.json --require-unambiguous
```

| Frozen manifest | Boundary queries | Exactly one eligible version | No eligible version | Ambiguous |
| --- | ---: | ---: | ---: | ---: |
| Synthetic refund policy | 36 | 25 | 11 | 0 |
| Archived PEP 719 | 132 | 54 | 78 | 0 |

An ordinary no-eligible-version boundary is an intentional abstention test,
not evidence that a source is missing. A conflict means multiple records for
the same fact are simultaneously eligible on the effective and knowledge
dates; the grader expects abstention, not arbitrary tie-breaking.

The report includes manifest digest, record count, boundary count, decision
counts, and ambiguous queries with their conflicting source IDs (no fact
values). Review it privately: dates, fact names, and IDs can be sensitive.

```python
from asof_guard import Corpus, audit_corpus

corpus = Corpus.from_json(trusted_records)
report = audit_corpus(corpus, limit=100)
print(report["boundary_cases"])
# Review report["ambiguous_cases"] before running your candidate.
```

The same boundary matrix is used by capture and complete-coverage suite
grading. One callback per query is the nominal capture count, not a provider
billing estimate; your own retries and tool calls may cost more. The audit
does not call a model, change the manifest, or reconstruct missing editions.
Unambiguous boundaries do not prove that the recorded dates or facts are true.

Exit 0 means the audit completed, including ambiguous manifests by default.
Use `--require-unambiguous` to exit 1 when ambiguous queries are present
(the report still prints). Empty manifests, invalid contracts, or an
exceeded `--limit` exit 2 with no report. The limit prevents silent truncation;
use the same explicit limit for later capture and grading.
