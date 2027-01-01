# Repeated runs: don't let the average hide one bad citation

An agent may return a correct historical citation on one attempt and a
future revision on the next, despite giving the same numeric answer.
The v0.5.0 repeat-trial gate requires exactly the planned number of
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
and 2 on an invalid contract or exceeded bound. The default JSON includes
query data and case IDs. In the development checkout, append `--format markdown`
to the same `repeat-suite` command for an aggregate-only CI job summary,
with coverage and stability counts but no digests, IDs, query data or values.
Exit codes are unchanged; aggregate counts may still be sensitive.
`--max-observations`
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

## Repeated model-context checks (v0.5.0)

Even a correctly cited answer can hide **uncited future evidence** in its
model input. Replay three separately tagged observation/context pairs from
the same query matrix, with a single deliberate context leak in trial 2:

```sh
python -m examples.repeated.context_replay unstable-context
python -m asof_guard repeat-context examples/corpus.json unstable-context/trial-1-observations.json unstable-context/trial-1-contexts.json unstable-context/trial-2-observations.json unstable-context/trial-2-contexts.json unstable-context/trial-3-observations.json unstable-context/trial-3-contexts.json --trials 3 --require-known-context > context-report.json
# Exit 1: all 108 ordinary answers and memberships pass; only 107 strict passes.
```

Use `--fix` when generating a new directory to produce a clean 108/108 replay.
The synthetic response content is held fixed. The strict failure comes from
a separately serialized model-facing card, not a response modification.
No model calls are made.

For a real application, capture each pair using a fresh acquisition ID.
`repeat-context` always requires the matching tag within each pair and
distinct tags across trials. It validates both observation and context
coverage and refuses cross-run pairing or reuse. If expected trials or either
coverage are incomplete, it omits stability entirely. It separates
intermittent value, citation, membership, strict knowledge and full passes.
Use `--require-known-context` only when all recorded context evidence IDs
are independently catalogued, otherwise run membership alone.
The default report is local JSON including case keys; review before sharing.
For a CI job summary, append `--format markdown` to the same command and
redirect to a local Markdown file (or the GitHub Actions job summary). It
includes aggregate coverage, per-trial pass counts and intermittent cases,
without case keys, capture IDs, digests or raw details. Counts may still
be sensitive. The exit codes remain identical (0 pass, 1 gate failure,
2 invalid contract with no report).
`--max-rows` caps planned and actual combined observation and context row
counts (not file bytes or per-row source counts).

SDK: `grade_repeated_context_suites(corpus, pairs, expected_trials=3, require_known_context=True)`,
where each pair is `(observations, contexts)` from an independent acquisition.
The same trusted `--plan` / `query_plan` is supported across all pairs.

## No-Git replay with the published v0.5.0 package

Use Python 3.10+ in a fresh virtual environment. The released wheel and
source archive are independent, verified downloads. The example needs the
source archive only for the fixture generator and its synthetic corpus; the
gate uses the installed wheel.

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.5.0/asof_guard-0.5.0-py3-none-any.whl#sha256=a1f80af54c971c3a29c0f5610c992973d752d7679d8aa4d8abfbf189e7b5b4f6'
curl --fail --location --output asof_guard-0.5.0.tar.gz https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.5.0/asof_guard-0.5.0.tar.gz
python -c "import hashlib, sys; from pathlib import Path; p=Path('asof_guard-0.5.0.tar.gz'); sys.exit(0 if hashlib.sha256(p.read_bytes()).hexdigest()=='305e68325747b263507c630da713a997839647a609a19ad3b813255cf02f5832' else 'Checksum mismatch')" && tar -xzf asof_guard-0.5.0.tar.gz
python asof_guard-0.5.0/examples/repeated/context_replay.py leaked-context
asof-guard repeat-context asof_guard-0.5.0/examples/corpus.json leaked-context/trial-1-observations.json leaked-context/trial-1-contexts.json leaked-context/trial-2-observations.json leaked-context/trial-2-contexts.json leaked-context/trial-3-observations.json leaked-context/trial-3-contexts.json --trials 3 --require-known-context --format markdown
# Exit 1: 107/108 strict passes, all 108 ordinary passes.
```

Stop if the checksum verification fails. Re-run the generator with a new
output directory and `--fix`, then grade the corresponding new files to see
108/108 passes (exit 0). These commands run no application or LLM calls;
they illustrate the exact gate on scripted synthetic captures.
