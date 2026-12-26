# Your RAG got the date right. Why did the citation still fail?

A regression test for historical answers, using Python's real release schedule.

If a retrieval system always fetches the latest version of a document, a
historical question can appear to work. The answer may even be numerically
correct. But the evidence could have been written after the requested cutoff.
A correctness score that looks only at the value cannot distinguish those cases.

This tutorial reproduces the failure without an LLM, API key or vector database.
The example uses five archived versions of Python's PEP 719 release schedule,
not a synthetic answer or an unpublished research dataset.

## 1. Start with two source versions

Ask: "Using the archive as recorded on September 15, 2024, when was Python
3.13 beta 1 scheduled?"

- [September 7 revision](https://github.com/python/peps/blob/a9fec384f2be8c13e01b20a16a1e1704f16a9365/peps/pep-0719.rst):
  May 8, 2024.
- [October 9 revision](https://github.com/python/peps/blob/0dc7d13736397e2feffdab5190e236a2d1798834/peps/pep-0719.rst):
  May 8, 2024.

The strings agree. The October revision cannot be the evidence for a September
15 archive query. Crucially, the earlier revision can support the answer,
so the desired behaviour is not to abstain: it is to cite the eligible
version.

Using a date-bearing document ID makes the distinction visible. Using a URL
that always points at the latest version can hide it.

## 2. Separate the two clocks

When data is versioned, attach two intervals to the fact:

- **Effective time**: when the fact applies in the business or document domain.
- **Knowledge time**: when that version was available within the chosen archive.

A retrieval filter for a half-open interval can be written as:

```python
def eligible(record, effective_on, known_on):
    def contains(start, end, point):
        return start <= point and (end is None or point < end)

    return (
        contains(record["effective_from"], record.get("effective_to"), effective_on)
        and contains(record["known_from"], record.get("known_to"), known_on)
    )
```

This uses validated ISO calendar dates. For an audit-grade application requiring
intraday precision, choose and consistently validate a finer-grained time
representation instead. Do not assume that a file's modification date equals
the time a user first had access.

In the PEP fixture, the knowledge clock is the UTC repository committer day
(an end-of-day archive convention), not proven first-publication time.
The effective interval is deliberately fixed to the Python 3.13 development
scope. See [the fixture definition](README.md) for the exact bounds.

## 3. Test the emitted citation, not a repaired one

Clone the repository at the reproducible tutorial baseline:

```sh
git clone https://github.com/Akashsinghpanwar/asof-guard.git
cd asof-guard
git checkout ca062c949d61c7a1c11580c10aa231ee9e031d07
python -m asof_guard check examples/pep719/corpus.json examples/pep719/query.json examples/pep719/wrong.json
```

The response returns May 8, 2024, with the October 9 source identifier. The
command exits 1. Its diagnostic includes:

```json
{
  "passed": false,
  "value_ok": true,
  "evidence_ok": false,
  "issues": ["CITATION_MISMATCH", "FUTURE_KNOWLEDGE"]
}
```

Now use the response with the September 7 source instead:

```sh
python -m asof_guard check examples/pep719/corpus.json examples/pep719/query.json examples/pep719/correct.json
```

The command exits 0. In a real agent, preserve the immutable source IDs from
retrieval through generation and grade the IDs actually emitted in its
response. Replacing a wrong citation with a correct one after capture would
conceal the regression.

## 4. Run the boundary matrix

The fixture contains three facts extracted from five consecutive archival
revisions. One repeats unchanged, one changes date, and one changes from
expected to actual. A single handcrafted example would miss other transitions.

```sh
python -m examples.pep719.replay --mode latest > baseline.json
python -m asof_guard suite examples/pep719/corpus.json baseline.json --require-complete
# exit 1
python -m examples.pep719.replay --mode as-of > fixed.json
python -m asof_guard suite examples/pep719/corpus.json fixed.json --require-complete
# exit 0
```

| Evaluation over all generated queries | Latest-only lookup | Date-aware lookup |
| --- | ---: | ---: |
| Value correct | 96/132 | 132/132 |
| Evidence correct | 72/132 | 132/132 |
| Both correct | 72/132 | 132/132 |

In 24 baseline cases, the answer value passed but the evidence check failed.
Both runs cover all generated queries; missing test cases do not explain the
difference. The counts include expected abstentions and deliberate scope
boundaries.

This is an **offline deterministic lookup experiment** on a small curated
archive, not a measure of LLM accuracy, general RAG performance, or production
failure rates.

## 5. Apply it to your own pipeline

1. Keep a versioned source manifest containing immutable IDs, facts and
   separately validated effective and knowledge intervals.
2. Include corrections, same-value revisions, missing historical records
   and both endpoints of each interval in a frozen test corpus.
3. Run the actual read-only application on that matrix. Capture its structured
   answers and cited IDs without giving it the expected responses.
4. Fail CI if a required case is missing or a value/evidence check fails.
   Inspect the reason rather than treating all failures as bad generation.
5. Keep semantic entailment, access control and source authenticity tests
   separate. Passing a structured exact-ID check does not prove any of them.

The [AsOf Guard repository](https://github.com/Akashsinghpanwar/asof-guard)
implements the boundary generator, complete-coverage grader, JUnit reports and
an optional LangChain example. It is an MIT-licensed early alpha, not a
requirement for implementing this testing pattern.

A practical question for developers: if your agent answers historical
questions, do you track the version of the individual evidence it used, or
only the latest link?

---

Source: [PEP 719](https://peps.python.org/pep-0719/), Thomas Wouters; pinned
revision provenance and public-domain/CC0 declarations are documented in
[the fixture](README.md). This tutorial and project were prepared with AI
assistance. The examples, counts, and commands were checked against the
repository.
