# Add a strict historical RAG gate to CI (development preview)

The ordinary gate may pass even when a model has seen an extra document
that was not known at the requested cutoff. This small copyable project
adds both strict knowledge availability and same-run capture binding.

This is an **unreleased development preview**, pinned to a reviewed commit
(`bc7df8b4d566c44b30503bbac67a168b764fab13`), not v0.3.0 or a PyPI release.
For a released-only setup, use the [v0.3.0 starter](../starter/README.md).
The core runtime uses only Python's standard library.

| Synthetic input | Ordinary | Citation membership | Strict knowledge |
| --- | ---: | ---: | ---: |
| Eligible sources | 8/8 | 8/8 | 8/8 |
| Eligible plus future sources | 8/8 | 8/8 | 2/8 |

The response and citation data are identical in the two runs. The six
failures are deliberately planted uncited future IDs, not a measured LLM
failure rate. Independently valid files swapped between runs refuse before
grading, even when their answer contents are identical.

## Try it locally

Copy this directory into an empty directory. Use Python 3.10+ and Git in
a fresh virtual environment. No model call, API key or service required.

```sh
python -m pip install 'git+https://github.com/Akashsinghpanwar/asof-guard.git@bc7df8b4d566c44b30503bbac67a168b764fab13'
python run_capture.py clean
python run_capture.py leak --contaminated

asof-guard context-suite corpus.json clean/observations.json clean/contexts.json --require-known-context --require-capture-id --format markdown
# exit 0: 8/8
asof-guard context-suite corpus.json leak/observations.json leak/contexts.json --require-known-context --require-capture-id --format markdown
# exit 1: 2/8 despite all eight ordinary passes

asof-guard compare-context corpus.json clean/observations.json clean/contexts.json leak/observations.json leak/contexts.json --require-known-context --require-capture-id --format markdown
# exit 1: six new knowledge failures, zero value/evidence/membership regressions
asof-guard context-suite corpus.json clean/observations.json leak/contexts.json --require-known-context --require-capture-id
# exit 2: invalid cross-run pair, no report
```

Use new directories for each capture. Each execution generates a new
opaque ID before calls. Do not edit that ID to make unrelated files match.

## Add it to your repository

1. Copy `corpus.json` and `run_capture.py` to `asof-regression/`.
2. Copy [workflow.yml](workflow.yml) to
   `.github/workflows/historical-evidence.yml`. The action and SDK pin
   the same tested development commit; the job fails on either gate.
3. Replace the reference manifest with independently maintained version
   records and replace the scripted `call_application` with your read-only
   test call. Capture actual evidence IDs **after** retrieval, reranking
   and serialization, together with the answer from the same execution.
4. Review the redacted JUnit and Markdown reports before sharing. They
   contain counts and corpus digests, not source IDs or raw answers.

For a pipeline with known failures, capture a trusted baseline once, review
and freeze it independently of the candidate; store sensitive inputs in
an authorized private location. Add `baseline` and `baseline-contexts`
to the workflow action's inputs alongside the current observations and
contexts, and retain both strict flags. Do not regenerate the baseline
from the candidate. The paired gate permits known failures but fails
new regressions per case; the absolute gate above is stricter.

The strict knowledge gate assumes all captured evidence IDs are catalogued
in the trusted reference. It does not grade relevance, textual entailment,
unrepresented prompt text, identity authentication, or causal reasoning.
Set application permissions, cost and timeouts independently. Never put
private logs, production manifests or API secrets in a public repository.
