# Add a strict historical RAG gate to CI (v0.4.0)

The ordinary gate may pass even when a model has seen an extra document
that was not known at the requested cutoff. This small copyable project
adds both strict knowledge availability and same-run capture binding.

This starter uses the [published v0.4.0 early alpha](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.4.0): the wheel is pinned by SHA-256 and the action by the matching release commit
(`2eef3156a2f434d6dd2fd8616a66b4baf61801bf`). No Git installation or PyPI package is required for the local replay.
The [older v0.3.0 starter](../starter/README.md) remains available for reproduction.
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

Save [corpus.json](corpus.json) and [run_capture.py](run_capture.py) in the same empty directory (use GitHub’s raw/download control).
Use Python 3.10+ in a fresh virtual environment. No Git checkout, model call, API key or service required.

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.4.0/asof_guard-0.4.0-py3-none-any.whl#sha256=3bc5f0ffed44621415f8c815f68bee21052c4053ce18c2216df640c7447e5de6'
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
   the same published release; the job fails on either gate.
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
from the candidate. The v0.4.0 gate verifies each pair’s matching ID; the
application must create a different acquisition ID for the candidate (later
development builds also reject duplicate tagged baselines). The paired gate permits known failures but fails
new regressions per case; the absolute gate above is stricter.

The strict knowledge gate assumes all captured evidence IDs are catalogued
in the trusted reference. It does not grade relevance, textual entailment,
unrepresented prompt text, identity authentication, or causal reasoning.
Set application permissions, cost and timeouts independently. Never put
private logs, production manifests or API secrets in a public repository.
