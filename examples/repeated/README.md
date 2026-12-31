# Repeated runs: don't let the average hide one bad citation

An agent may return a correct historical citation on one attempt and a
future revision on the next, despite giving the same numeric answer.
The development repeat-trial gate requires exactly the planned number of
complete captures and reports stability by individual query.

The supplied replay performs three deterministic callback captures, with
one deliberately wrong citation injected into the second trial. It is
a controlled test of the gate, not a stochastic model experiment.

```sh
python -m examples.repeated.replay unstable
python -m asof_guard repeat-suite examples/corpus.json unstable/trial-1.json unstable/trial-2.json unstable/trial-3.json --trials 3 --require-capture-id > unstable-report.json
# Exit 1: 107/108 full passes, all 108 values correct, one intermittent citation.

python -m examples.repeated.replay fixed --fix
python -m asof_guard repeat-suite examples/corpus.json fixed/trial-1.json fixed/trial-2.json fixed/trial-3.json --trials 3 --require-capture-id > fixed-report.json
# Exit 0: 108/108 full passes.
```

For the unstable case, 35 of 36 queries pass on every trial; one query
passes only 2/3, with the failed trial index preserved. Aggregate value
accuracy remains exact. The report counts intermittent value, evidence
and full passes separately (success on at least one but not every trial).

The expected trial count is explicit: providing only two files when three
are required fails even if they are perfect. Any trial with missing or
unexpected case IDs fails the gate; duplicate observations or mismatched
corpus digests are invalid. Per-case stability is omitted if coverage or
trial count is incomplete, rather than treating missing results as success.
Use the same trusted `--plan plan.json` for each trial if testing a curated
query subset. The command exits 0 only on complete coverage and every
trial passing, 1 on an observed failure or incomplete required coverage,
and 2 on an invalid contract or exceeded bound. `--max-observations`
bounds the planned and actual total; no automatic retries or paid calls
are made.

Each replay captures a fresh opaque ID at acquisition. The strict
`--require-capture-id` option also rejects untagged legacy captures, and a
duplicate tagged ID is always invalid, even when the observations are perfect.
For example passing the same saved trial file three times now exits 2 rather
than giving a misleading 108/108 report. Distinct IDs do not prove independent
model calls; they catch accidental reuse only. The report exposes counts of
tagged trials, not raw run IDs. Legacy files without IDs remain supported
when strict mode is not selected.

Python: `grade_repeated_suites(corpus, trials, expected_trials=3, require_capture_id=True)`.
Allocate a fresh ID with `uuid.uuid4().hex` before each actual capture and use
`capture_suite(..., capture_id=run_id)`; never assign a new ID to an old file.

Use independent actual application captures in real evaluations and freeze
the corpus, query plan, model, prompt and retrieval configuration as
appropriate. The evaluator cannot verify that files represent independent
model calls or that the application emitted truthful source IDs.
This is a conservative release gate, not a confidence interval, statistical
test, or general reliability guarantee.
