# Verify point-in-time citations in an existing Promptfoo eval

An answer-only assertion may pass if a retrieval pipeline returns the right
number from a later or superseded revision. Use an AsOf Guard Python
assertion alongside Promptfoo's local evaluation runner to expose the
difference between value correctness and evidence correctness.

This is a runnable **local, deterministic** synthetic replay, not a model
benchmark. It wraps the existing read-only retriever and does not call any
model. The provider receives only the query fields; the custom assertion
grades its real emitted JSON value and source IDs against the independently
maintained corpus. The benchmark is the same 36-case synthetic refund
fixture used by the CLI and pytest examples.

## Run it

Use Python 3.12 and Node 24.15+ (tested with Promptfoo 0.128.0).
From the repository root, in a fresh environment (POSIX shell):

```sh
python -m pip install .
# Disable common hosted/telemetry/update features; no cloud or sharing setup.
export PROMPTFOO_DISABLE_TELEMETRY=1
export PROMPTFOO_DISABLE_UPDATE=1
export PROMPTFOO_DISABLE_REMOTE_GENERATION=true
export PROMPTFOO_DISABLE_SHARING=1
export PROMPTFOO_SELF_HOSTED=1
export PROMPTFOO_PYTHON="$(command -v python)"
export PYTHONPATH="$PWD"

python -m examples.promptfoo_demo.config --mode as-of > examples/promptfoo_demo/asof.generated.json
npx --yes promptfoo@0.128.0 eval -c examples/promptfoo_demo/asof.generated.json --no-cache --max-concurrency 4 -o asof-results.json
# exit 0: 36 passed
python -m examples.promptfoo_demo.verify_export --mode as-of asof-results.json

python -m examples.promptfoo_demo.config --mode effective-only > examples/promptfoo_demo/baseline.generated.json
npx --yes promptfoo@0.128.0 eval -c examples/promptfoo_demo/baseline.generated.json --no-cache --max-concurrency 4 -o baseline-results.json
# exit 100 in the pinned version: 21 assertion failures, 0 execution errors
python -m examples.promptfoo_demo.verify_export --mode effective-only baseline-results.json
```

Initial tool installation may require network access. These settings disable
common hosted features but are not a network firewall. There are no provider
API keys or model calls in this example. See Promptfoo's official
[Python provider](https://www.promptfoo.dev/docs/providers/python/),
[Python assertion](https://www.promptfoo.dev/docs/configuration/expected-outputs/python/)
and [telemetry controls](https://www.promptfoo.dev/docs/configuration/telemetry/).

| Local retrieval policy | Correct value | Correct evidence | Full pass |
|---|---:|---:|---:|
| Effective date only | 27/36 | 15/36 | 15/36 |
| Effective date + knowledge cutoff | 36/36 | 36/36 | 36/36 |

In the baseline, 12 cases have a correct value but incorrect evidence. The
grader produces explicit independent binary metrics rather than letting
a high average excuse any failure. The export verifier recomputes query
identity from the actual exported query fields, compares every observed
response to the corpus, checks aggregate metrics, and requires complete
coverage. Promptfoo may redact hash-like variables in exported reports,
so the verifier does not infer identity from redacted hashes. The in-process
assertion separately checks the corpus digest and case ID.

## Adapt to your own Promptfoo workflow

Reuse the [assertion function](promptfoo_demo/assertion.py) with a trusted,
independently maintained corpus. The [config generator](promptfoo_demo/config.py)
exposes query fields, case IDs and corpus digest to the eval, not gold
answers. The [provider](promptfoo_demo/provider.py) parses only the query
prompt and returns the actual structured application output; replace it with
your own read-only app integration. Do not rewrite or reconstruct source IDs
after the model responds. Return invalid responses as failures and check
full generated coverage in CI.

Promptfoo JSON exports retain query fields and application outputs; review
them before sharing. The fixture is synthetic. No employer or private data
is included.
