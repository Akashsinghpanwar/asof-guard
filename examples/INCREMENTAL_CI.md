# Adopt point-in-time regression checks incrementally (development)

Existing AI pipelines may have known citation failures. Requiring 100% on
the first day could block onboarding, but allowing any equal aggregate
score can hide regressions. The incremental gate compares individual
value and evidence outcomes on two complete captures of the same trusted
corpus and query scope.

Start with a frozen, independently captured baseline from the currently
deployed pipeline. Keep the raw capture private if it contains sensitive
material. Review it before approving a baseline; never regenerate it from
the proposed change to hide regressions.

```sh
asof-guard compare corpus.json frozen-baseline.json candidate.json --format junit > regression.xml
```

Exit 0 means there are **no newly failing value or evidence dimensions**,
not that the candidate has no failures. Exit 1 means at least one new
failure or incomplete/unexpected coverage on either capture. Invalid
input exits 2. Use the same `--plan` and `--limit` for both captures if
testing a custom query scope. Keep the absolute full suite gate for
release targets that require complete success.

## Reusable GitHub Actions gate

In a development checkout of AsOf Guard, the composite action accepts an
optional `baseline` file. For external projects, pin the exact reviewed
development commit containing this feature (the v0.2.0 release predates it).
The example uses a local action checkout:

```yaml
- uses: ./
  with:
    corpus: corpus.json
    baseline: frozen-baseline.json
    observations: candidate.json
    report: incremental.xml
    markdown-report: incremental.md  # optional (current development checkout)
```

Without `baseline`, the action still requires **every** observation to
pass with complete coverage. The action prints absolute baseline and
candidate pass totals. In incremental mode the JUnit suite is named
`asof-guard-no-new-regressions` and properties retain both absolute pass
counts and coverage. JUnit testcase counts count gate checks (one pass
sentinel, failing changed cases, or coverage failures), not candidate
observations. No query text, raw response, source ID or expected value is
included. Hashes and counts may still be sensitive.

## Human-readable comparison

In the current development checkout, use `--format markdown` or the optional
`markdown-report` action input (not available in the v0.3.0 release).
The same paired grade produces both JUnit and Markdown when requested.
The summary separates absolute pass totals from value/evidence transitions,
shows incomplete coverage on either side without inventing transitions,
and contains no raw queries, responses, case IDs or source IDs.
A passing incremental report explicitly does not imply an absolute pass.
Review hashes and counts before publishing. Both action paths must be
distinct new files inside the workspace.

```sh
asof-guard compare corpus.json frozen-baseline.json candidate.json --format markdown
```

## Reproduce the gate

```sh
python -m examples.retrieval_demo --mode effective-only > baseline.json
python -m examples.retrieval_demo --mode as-of > candidate.json
asof-guard compare examples/corpus.json baseline.json baseline.json --format junit
asof-guard compare examples/corpus.json baseline.json candidate.json --format junit
asof-guard compare examples/corpus.json candidate.json baseline.json --format junit
```

Expected: 15/36 → 15/36 permits no new regressions (21 pre-existing
failures remain); 15/36 → 36/36 permits improvement; 36/36 → 15/36 fails
with 21 regressed cases. A swap that keeps the same aggregate pass count
but introduces a failure on a different query also fails. Both baseline
and candidate must have complete matching scope; no comparison occurs
when either is incomplete. This is a deterministic fixture, not an LLM
accuracy benchmark.
