# AsOf Guard — full developer guide

**Your RAG answered 30 days. It was right. Its evidence was wrong.**

An offline Python toolkit to catch stale, future, or superseded evidence in AI answers. Test against the facts and document versions that applied at the time of the question, not just today's answer. No LLM judge, API key, telemetry, or vector database required.

```text
Question:    What refund window applied on Feb 10?
Expected:    30 days, refund-v1
AI answer:   30 days, refund-v2 (published Mar 15)
Value:       PASS
Evidence:    FAIL — future knowledge / not yet effective
```

This is an early alpha. The refund example is synthetic. In a second,
real archived Python release-schedule replay, 24 of 132 baseline queries
returned a correct value with the wrong evidence; the date-aware lookup
passed all 132. This is a deterministic replay, not model-accuracy data.

[Read the developer tutorial](examples/pep719/tutorial.md) ·
[Watch the animated explanation on DEV](https://dev.to/akashsinghpanwar/your-rag-got-the-date-right-why-did-the-citation-still-fail-4577) ·
[Try the offline playground](#interactive-playground) ·
[v0.3.0 GitHub pre-release](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.3.0) ·
[Share a use case or issue](https://github.com/Akashsinghpanwar/asof-guard/issues/new/choose)

![Archived Python 3.13 schedule replay: same May 8 value, October 9 citation fails a September 15 cutoff; date-aware September 7 citation passes. Latest-only passes 72 of 132 cases; date-aware passes 132 of 132.](docs/evidence-flow.png)

## Interactive playground

**No installation:** open the [development standalone HTML file on GitHub](https://github.com/Akashsinghpanwar/asof-guard/blob/main/docs/index.html),
use GitHub's download/raw-file control to save `index.html`, then open it
locally in your browser. GitHub's source viewer does not execute the demo.

Choose a synthetic or real archived corpus and inspect actual captured
results side by side. The HTML is generated from Python suite outputs,
not a separate JavaScript evaluator. It works offline, has no analytics,
and needs no model. The displayed cases are representative; summary counts
cover the entire fixture. Changing the corpus, case or context mode updates
the page fragment; reopening the same page with that fragment restores the
selection. No history is transmitted or stored by the demo.

The initial v0.1.0 release predates the playground and newer integrations.
Use the demo-capable checkout below, not the initial release archive, to
regenerate the page with `python -m examples.build_playground`. The development
context switch holds scripted correct answers fixed and compares independently
generated eligible and latest-version context IDs, detecting 16/36 and 48/132
mismatches in the latter condition. A third mode adds deliberately planted
not-yet-known same-fact evidence without changing membership or citations:
36/36 and 132/132 ordinary membership passes become 6/36 and 24/132 under
the opt-in strict knowledge gate. These are controlled stress tests, not
model behaviour measurements. See [strict context checks](examples/CONTEXT.md#reject-uncited-future-evidence-development).

## Install

**Latest early alpha (v0.6.1):** [Download the released package](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.6.1) in a fresh Python 3.10+ environment:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.1/asof_guard-0.6.1-py3-none-any.whl#sha256=78aaf6d6434b72d59986fee1dd15eae0ffb67e2d18589d77cfd15cf87762d5db'
asof-guard --help
```

The dependency-free core is tested on CPython 3.10–3.14 in current development CI. The released v0.6.1 wheel was also installed and its CLI smoke tested on CPython 3.14; optional SDK examples have their own dependency and runtime requirements. No PyPI upload yet.

**Historical early alpha (v0.6.0):** [Download the released package](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.6.0) with Python 3.10+ and a fresh virtual environment:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.0/asof_guard-0.6.0-py3-none-any.whl#sha256=c0ef359ac1ab4f0c249f5ab124a456d7f89a252e45f02b247db49963113ec3cb'
asof-guard --help
```

v0.6.0 adds the optional obsolete-context gate; see the [SQLite policy example](examples/eligible_starter/README.md). The v0.5.0 source tag includes the [repeated-context gate and replay](examples/repeated/README.md#no-git-replay-with-the-published-v050-package). Earlier v0.4.0 and v0.3.0 pins remain reproducible. No PyPI upload.


**Published early alpha (v0.3.0):** Python 3.10 or newer. Install the
verified wheel, pinned by SHA-256, in a fresh environment:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.3.0/asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee'
asof-guard --help
```

This release includes both CLI demos, context capture and membership,
the archived benchmark, batch adapters, history and query planning,
incremental CI and tested integration examples. No PyPI release exists.

**Reproduce the release's source examples:** use the immutable tag:

```sh
git clone https://github.com/Akashsinghpanwar/asof-guard.git
cd asof-guard
git checkout --detach v0.3.0
python -m pip install -e .
```

For the context-aware CI starter, [download the pinned starter snapshot](examples/starter/README.md#get-the-starter-files),
added after the v0.3.0 tag and tested with its wheel. The release source
archive itself contains the earlier citation-only starter.

The [release CI](https://github.com/Akashsinghpanwar/asof-guard/actions/runs/52594593991)
passed all 20 jobs. Main contains later development work. Use separate
virtual environments to avoid mixing the published wheel with a checkout.

Current development input decoders reject JSON or JSONL records (including separate provider response text and CSV JSON value cells) nested deeper than 64 containers before decoding. Brackets inside strings do not count. This is an input-shape bound, not a size or general log-redaction guarantee.

Development CLI document output is UTF-8, independently of the Python
stdout locale. When piping JSON or reports into another process, read the
bytes as UTF-8; use a byte-preserving redirect (some older shells transcode
native command output). The v0.3.0 CLI may require setting
`PYTHONIOENCODING=utf-8` for multilingual JSON.

## Try it in 30 seconds

Prefer notebooks? [Open the quickstart in Colab](https://colab.research.google.com/github/Akashsinghpanwar/asof-guard/blob/main/examples/quickstart.ipynb) or run [the notebook](examples/quickstart.ipynb) in a fresh Jupyter kernel. It installs the published checksum-pinned v0.6.1 wheel and runs eligibility, context-membership, knowledge-cutoff, and opt-in same-fact context checks on a custom manifest. No API key or model call.

The published v0.3.0 wheel includes a self-contained CLI demo.

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.3.0/asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee'
asof-guard demo
# Value: PASS | Evidence: FAIL (future revision)
# Full boundary replay: 15/36 -> 36/36
asof-guard demo --format json
asof-guard demo --context
```

No source checkout or API key is required. The demos grade actual outputs
from the bundled synthetic corpus. Exit 0 means the controlled comparison
worked; intentional baseline failures are not production correctness tests.
JSON includes sample responses, issue codes, counts and corpus digest.

From the demo-capable checkout above, run:

```sh
python -m asof_guard check examples/corpus.json examples/query.json examples/wrong.json
# exit 1: value correct, evidence incorrect
python -m asof_guard check examples/corpus.json examples/query.json examples/correct.json
# exit 0
python -m unittest discover -s tests -v
```

Generate edge cases at each document-version boundary:

```sh
python -m asof_guard cases examples/corpus.json > cases.json
```

The default matrix includes gold labels for evaluator use. In the latest
development checkout (`git switch main` if you used the pinned revision),
use `--queries-only` to export the same IDs and dates
without calculating or disclosing expected labels to your candidate. See
[the external runner guide](examples/QUERY_ONLY.md). Use the returned
query fields with your own AI pipeline. Capture its actual structured
output, then run `python -m asof_guard suite corpus.json observations.json`.
For unordered external JSONL results, the latest development checkout also
includes `assemble`, which joins responses to trusted queries by snapshot
digest and case ID ([batch guide](examples/QUERY_ONLY.md#join-asynchronous-or-external-batch-results)).
The observations file is an object with `corpus_sha256` (from the cases output)
and an array `observations` containing objects with `query` and `response`.
Use a pinned corpus snapshot, not the live latest revision, for repeatability.

For many independent facts, the newer development checkout also includes a
[reproducible scale benchmark](examples/SCALE.md) for indexed boundary
generation. It preserves the complete matrix and evidence rules.

### Export a structured generation schema

In the latest development checkout, run `python -m asof_guard response-schema`
(or call `response_schema()` in Python). The optional generation contract
separates answers (non-null scalar and citations) from abstentions (null and
no citations). [See the schema guide](examples/RESPONSE_SCHEMA.md) for provider
limitations and a replay of actual malformed model responses, plus a [paired local decoder
audit](examples/LOCAL_MODEL.md#paired-decoder-audit-28-dec-2026). The grader still
checks values and evidence independently.

### Audit a version manifest before model calls

The latest development checkout includes `audit`; review ambiguous
eligible revisions and the exact boundary-query count before dispatching
your application. See [the manifest audit guide](examples/AUDIT.md).

### Import an existing evidence spreadsheet

For a trusted version manifest exported as CSV, use the [strict CSV importer](examples/CSV_IMPORT.md)
in the pinned development checkout above. Explicit JSON scalar cells and ISO dates
keep the same normalized corpus digest without guessing values or dates.

### Reproduce a real class of retrieval bug without an API key

Run a toy policy retriever against all 36 generated boundary queries:

```sh
python -m examples.retrieval_demo --mode effective-only > baseline.json
python -m asof_guard suite examples/corpus.json baseline.json --require-complete
# exit 1: 21 evidence failures, including 12 correct-value/wrong-citation answers

python -m examples.retrieval_demo --mode as-of > fixed.json
python -m asof_guard suite examples/corpus.json fixed.json --require-complete
# exit 0: all 36 cases pass
```

| Synthetic retriever | Value correct | Evidence correct | Full pass |
| --- | ---: | ---: | ---: |
| Effective date only | 27/36 | 15/36 | 15/36 |
| Effective date + knowledge cutoff | 36/36 | 36/36 | 36/36 |

The first retriever picks the newest published version matching the effective
date, even if published after the requested knowledge cutoff. The second
filters on both dates and abstains on ambiguous matches. Neither consumes the
expected answers; both return actual outputs from their independent retrieval
logic. This deliberately small synthetic fixture demonstrates the bug and
its test, not the accuracy of an LLM on real data. Replace
`retrieve` in [the example](examples/retrieval_demo.py) with your own
retrieval/generation call and return the exact emitted source IDs.

### Try real archived source revisions

The [PEP 719 fixture](examples/pep719/README.md) contains five pinned
public-domain/CC0 Python 3.13 release-schedule revisions, 15 fact-version
records and 132 generated boundary cases. It demonstrates a correct repeated
beta date cited from a future revision, a changed planned final date, and
an expected-to-actual status update. The knowledge clock is the recorded
UTC Git commit day, not verified first-publication time; the effective
scope is deliberately fixed for this archival example. Source hashes
and an optional verifier are included. Run the [full archival replay](examples/pep719/README.md#replay-the-failure-across-the-full-fixture)
to see 24 correct-value but wrong-evidence cases across all 132 queries.
For other evaluation harnesses, use the [portable query and gold files](examples/pep719/dataset/README.md)
or the [public Hugging Face dataset](https://huggingface.co/datasets/akash018/asof-guard-pep719).

### Test SQL-backed retrieval

The [SQLite tutorial](examples/SQLITE.md) runs actual parameterized queries
on both frozen fixtures and catches the same cutoff regression without a model
or database server. Use the pinned development checkout above.

### Catch cutoff filters applied after top-k retrieval

In the latest development checkout, the [SQLite FTS5 example](examples/FTS.md)
shows a different failure: filtering a future revision out *after* top-1
ranking causes false abstentions even when an eligible older version exists.
The controlled archival replay improves from 84/132 to 132/132 full passes
when knowledge eligibility is applied before the limit.

### Test document version activation and rollback

The [activation replay](examples/activation/README.md) models a successful
update, failed index, and rollback to an earlier revision. It demonstrates why
a correct value need not prove the historical activation ID is correct. Use
the pinned development checkout above.

### Prevent silently skipped tests in CI

For a full boundary regression, capture one response per generated query
(with its optional `case_id`) and enforce exact coverage:

```sh
python -m asof_guard suite corpus.json observations.json --require-complete
```

Complete mode reports covered, missing and unexpected case IDs, returning exit
1 if any are missing or unexpected even when all captured answers are correct.
Duplicate queries, mismatched IDs and invalid input return exit 2. Use the
same `--limit` for generation and complete grading when increasing the default
10,000-case cap. Without this flag, custom subsets and repeat trials remain
supported. A missing response is not a successful test.

The same report is available in Python via
`grade_suite(corpus, observations, require_complete=True)`.
The SDK requires an actual Python boolean for this policy; null, numeric or string values raise `ContractError`.

### Publish regression reports in CI

```sh
python -m asof_guard suite corpus.json observations.json --require-complete --format junit > asof-report.xml
```

Import the JUnit XML into your CI test-report viewer. Both incorrect answers
and missing/unexpected observations appear as failures, including when every
submitted answer passed. Exit codes stay the same as JSON mode (0 success,
1 regression, 2 invalid input; invalid input emits no report). Repeated
trials in partial mode receive distinct test names. XML contains case IDs,
reason codes and corpus digest, not raw answers, fact names or source IDs.
Keep the JSON report privately if you need full expected-value diagnostics.
The Python equivalent is `junit_xml(grade_suite(corpus, observations,
require_complete=True))`.

### Read a concise CI job summary

The pinned development checkout above supports `--format markdown` for
aggregate diagnostics. Capture your observations and run:

```sh
python -m asof_guard suite corpus.json observations.json --require-complete --format markdown
```

The report distinguishes a full pass from an observations-only pass, and
shows incorrect evidence even when values were correct. Missing and unexpected
cases still fail complete mode. The CLI keeps its existing 0/1/2 exit codes.
Use `markdown_summary(grade_suite(...))` in Python. A GitHub Actions step
can preserve the exit code while adding the summary:

```yaml
- name: Evidence regression summary
  shell: bash
  run: |
    summary=$(mktemp)
    rc=0
    python -m asof_guard suite corpus.json observations.json --require-complete --format markdown > "$summary" || rc=$?
    if [ -s "$summary" ]; then cat "$summary" >> "$GITHUB_STEP_SUMMARY"; fi
    rm -f "$summary"
    exit "$rc"
```

The summary uses aggregate counts, fixed issue codes and the corpus digest,
not raw values, fact names, dates or source IDs. Review even aggregates and
digests before publishing. This snippet is independent of the composite
action below, which continues to emit JUnit XML.

### Add a CI gate with the GitHub composite action

Once your test pipeline has captured its actual observations, use the
repository's [composite action](action.yml) as a workflow step. It needs
Python 3.10+ on the runner, a trusted manifest and captured JSON files.
It performs no model calls and doesn't install runtime dependencies.

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with:
    python-version: '3.12'
# Your application's test step generates observations.json here.
- uses: Akashsinghpanwar/asof-guard@2eef3156a2f434d6dd2fd8616a66b4baf61801bf
  with:
    corpus: corpus.json
    observations: observations.json
    report: asof-report.xml
    limit: '10000'
```

This action is pinned to the immutable commit of [v0.4.0](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.4.0).
It always enforces complete boundary coverage by default and fails the job
on wrong or absent evidence. A valid but failing suite writes the JUnit
report and exits 1. Invalid input exits 2 without a report. Paths must be
files within the checked-out workspace; choose a fresh report path in an
existing directory. The action refuses to overwrite existing files, logs
only counts and does not automatically upload artifacts. Keep input data
and reports within the intended trust boundary.

To gate future or unknown evidence in the actual model context, supply both
acquisition-matched capture files. The [strict starter](examples/strict_starter/README.md)
contains a complete runnable example with the same pinned release.

```yaml
- uses: Akashsinghpanwar/asof-guard@2eef3156a2f434d6dd2fd8616a66b4baf61801bf
  with:
    corpus: corpus.json
    observations: observations.json
    contexts: contexts.json
    require-known-context: 'true'
    require-capture-id: 'true'
    report: strict-report.xml
    markdown-report: strict-report.md
```

The action works directly from the repository; neither a Marketplace listing
nor PyPI installation is required. It checks structured captured evidence, not
textual entailment or general model accuracy.

### Use AsOf Guard inside Promptfoo

The [local Promptfoo integration](examples/PROMPTFOO.md) uses its real Python
provider and custom assertion APIs. It captures all 36 synthetic boundary
queries, reports value and evidence correctness independently, and verifies
the actual exported responses for complete coverage. Use a newer development
checkout containing the example.

### Capture actual local-model responses

The [local llama.cpp-compatible example](examples/LOCAL_MODEL.md) sends
the synthetic refund scenario to a user-started loopback model server,
captures its emitted JSON and citation IDs, and grades them without an LLM
judge. The default six-case smoke test is deliberately small; full boundary
coverage is optional. Use a newer development checkout containing the
example.

## Python API

```python
import json
from pathlib import Path
from asof_guard import Corpus, Query, grade

corpus = Corpus.from_json(json.loads(Path("examples/corpus.json").read_text()))
query = Query.from_dict({
    "fact": "refund_days",
    "effective_on": "2026-02-10",
    "known_on": "2026-02-10",
})
observed = {"status": "answer", "value": 30, "source_ids": ["refund-v2"]}
result = grade(corpus, query, observed)
assert result["value_ok"]
assert not result["evidence_ok"]
```

### Use your existing pytest suite

The [pytest integration example](examples/PYTEST.md) runs a complete evidence
regression as one ordinary pytest test, plus a strict model-context test for
uncited future evidence. Use the pinned development checkout above.

### Plug your existing pipeline into the boundary suite

The synchronous capture adapter calls your application once per generated
query, without passing expected answers to it. No framework dependency.
Replace the callback below with your own function returning the observed
`status`, scalar `value` (for an answer), and actual `source_ids`:

```python
from asof_guard import capture_suite, grade_suite, junit_xml

# Provide your own respond(query_dict) -> response_dict callable.
# Preview len(corpus.cases(limit=100)) before making paid API calls.
observations = capture_suite(corpus, respond, limit=100)
report = grade_suite(corpus, observations, require_complete=True, limit=100)
if not report["coverage"]["complete"] or report["summary"]["passed"] != report["summary"]["total"]:
    raise SystemExit("Historical evidence regression failed")
```

The case cap is checked before any application calls, not used to silently
truncate them. Capture copies the query and response, preserving exact citations
and repeated IDs; malformed responses or callback errors abort with
`CaptureError` containing the failing case ID, rather than fabricating an
abstention or pretending a partial run is complete. In the development checkout,
ordinary `CaptureError` tracebacks suppress chained provider/validation error
messages. This is not complete log redaction: exception context, frame locals,
case IDs and callback logging can still be sensitive; share only reviewed
aggregate diagnostics. There are no automatic
retries, timeouts, network requests or model integrations in AsOf Guard itself.
Your callback controls those, including cost and side effects; use a test
environment, not action-taking production agents. See the runnable offline
[retriever example](examples/retrieval_demo.py) for a complete implementation.
The returned observations can be saved as JSON and graded again without
calling the model.

### Capture an async pipeline with bounded concurrency

If your application already has an asynchronous API, await the async capture
adapter with an explicit request limit and concurrency:

```python
from asof_guard import capture_suite_async, grade_suite

async def run_checks(corpus, respond_async):
    observations = await capture_suite_async(
        corpus, respond_async, limit=100, max_concurrency=4
    )
    return grade_suite(corpus, observations, require_complete=True, limit=100)
```

The callback receives only the query, and must return the actual structured
response including emitted citations. The default concurrency is 1; increase
it deliberately for an existing async service. The adapter preflights all
cases, runs at most the requested number of ongoing calls, and saves results
in deterministic query order even if calls complete out of order. On a
callback or contract failure it stops scheduling, cancels and awaits remaining
workers, and raises an error rather than returning a partial suite.
Cancellation is cooperative: it cannot undo external requests already sent.
Set timeouts, rate limits and spending safeguards in your own callback; use
test-only read paths, not live action-taking agents.

### LangChain: test the output of a real Runnable

[Runnable integration tutorial](examples/LANGCHAIN.md): install the optional
`langchain-core` package and run a two-stage async chain over local synthetic
Documents. The baseline passes 15/36 cases; the date-aware chain passes 36/36.
No model calls, API keys, or required LangChain dependency in AsOf Guard.

## Compare candidate and baseline without hiding regressions

The pinned development checkout above supports paired regression checks.
Use the exact commit you validate for your own CI.

```sh
python -m examples.retrieval_demo --mode effective-only > baseline.json
python -m examples.retrieval_demo --mode as-of > candidate.json
python -m asof_guard compare examples/corpus.json baseline.json candidate.json
# exit 0: no newly failing value or evidence checks
python -m asof_guard compare examples/corpus.json candidate.json baseline.json
# exit 1: value/evidence regressions
```

Both inputs must be original captured observations from the same frozen
corpus and cover every generated case exactly once. The report pairs by case
ID rather than position, describes value, evidence and full-pass transitions,
and lists changed case IDs with their diagnostics. Equal aggregate scores
can still conceal a regression on an individual case.

Exit 0 means **no new value or evidence failures**, not that all cases pass.
Existing failures remain visible in the absolute summaries. Exit 1 means
a regression or incomplete/unexpected coverage (no partial comparison);
exit 2 means an invalid input, duplicate query, mismatched digest or limit.
Use `suite --require-complete` alongside this command when every check must
pass. It does not measure changes in severity within an already failing
dimension. The Python API is `compare_suites(corpus, baseline, candidate)`.

## Two dates, not one

- `effective_on`: the date the policy/fact must apply to.
- `known_on`: the date by which the information must have been known.

Each fact version needs a unique source ID, exact fact key, scalar value,
`effective_from`, and `known_from`. Optional `effective_to` and `known_to`
are exclusive endpoints; null means open-ended. All dates are ISO
calendar days (not timestamps). A correction is represented by retiring the
old knowledge interval and adding the corrected record. An overlap is
ambiguous even when two values match: we abstain rather than guess.
If a document edition contains several facts, [assign distinct fact-version IDs](examples/MULTIFACT.md) rather than using the parent document ID for every citation.
An answer must include one exact eligible citation and the expected scalar
with matching JSON representation. An abstention has empty source IDs and
no value. Missing or multiple eligible records require abstention.
The corpus digest pins normalized records independent of input order. A corpus
snapshot is read-only: its records, citation index and digest cannot be
reassigned through the public API. Build a new Corpus to change the manifest.
Direct Python Record and Query constructors validate the same contracts as
the JSON loaders; pass datetime.date objects (not datetime timestamps).
Invalid fields and intervals raise ContractError.

## Where it fits

Use on versioned policies, price lists, analytics snapshots, product manuals,
or any structured facts your AI retrieves at a specified cutoff. Unlike a
general RAG judge, it does not infer semantic entailment from text. Unlike
another vector store, it tests your existing application after retrieval and
generation. It does not reconstruct missing document history, verify external
source authenticity, extract facts, or prove production security. Keep the
trusted timeline manifest independent of the model and never fill missing
timestamps with guesses. The corpus must represent the authoritative
versions/corrections; tests only cover facts and time windows in that manifest.
A passing fixture is not a guarantee that the rest of an agent is correct.

## Roadmap

- Import/export adapters for common frameworks and evidence shapes.
- Realistic licensed versioned example corpora and independently reviewed cases.
- More integrations based on reproducible developer use cases.

Contributions and real-world problem reports are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). No employer data
or unreleased research is included. AI assistance was used in development;
the maintainer is responsible for reviewing and validating changes.

MIT licensed.

### Optional same-fact eligibility policy (development)

For applications that promise only eligible versions of the queried fact, the development CLI and action support `require-eligible-fact-context`, implying the global no-future/unknown context gate. See [the policy and exact offline example](examples/CONTEXT.md#reject-known-but-ineligible-same-fact-context-development). Existing v0.5.0 installs do not have this option.
