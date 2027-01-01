# Add a deterministic historical-evidence metric to DeepEval

A RAG chatbot may answer "30 days" correctly and even cite the right policy,
while receiving an extra policy revision that wasn't available on the requested
date. An evaluator that checks only the answer or cited evidence can miss that
leak. This [DeepEval custom metric](https://deepeval.com/docs/metrics-custom)
uses AsOf Guard to grade the recorded source IDs at the actual input boundary.

The example runs on the bundled synthetic refund-policy corpus. It does not
call an LLM, judge, embedding model, or API. The same scripted answers and
citations are held fixed in both conditions.

## Try a standalone local replay

In a new Python 3.12 virtual environment, save [demo.py](demo.py) and install
the tested optional SDK and published wheel:

```sh
python -m pip install deepeval==4.3.7 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.5.0/asof_guard-0.5.0-py3-none-any.whl#sha256=a1f80af54c971c3a29c0f5610c992973d752d7679d8aa4d8abfbf189e7b5b4f6'
python demo.py
```

| Context | Membership and evidence metric | Strict knowledge metric |
| --- | ---: | ---: |
| Eligible versions | 36/36 | 36/36 |
| Uncited future versions planted | 36/36 | 6/36 |

The checks use binary scores and a threshold of 1. No score interpolation,
LLM judge or correctness estimate. These are controlled tests rather than an
estimate of model failure rates.

## Use with DeepEval's existing test entry point

The optional metric implements synchronous and asynchronous measures and is
compatible with the tested `assert_test` entry point. The example's
`LLMTestCase.input` stores the evaluator's immutable case ID; its
`actual_output` contains the structured recorded response JSON and
`retrieval_context` contains independently captured source IDs, not prose
chunks. Do not combine that ID-only field with a semantic metric that expects
full text; make a separately scoped test case for such metrics.

```python
from deepeval import assert_test
from demo import AsOfEvidenceMetric, capture_cases

corpus, plan, cases, observations, contexts = capture_cases("clean")
assert_test(cases[0], [AsOfEvidenceMetric(corpus, plan["cases"][0]["query"])])
```

Use the same evaluator-owned manifest and query plan for all variants. Do not
construct the reference or context from the candidate's emitted citations.
The per-case metric is not a coverage check: the demo additionally calls
`grade_context_suite` with the full trusted scope and matching acquisition IDs.
That independent complete-suite check rejects missing or duplicate cases.
Do not reuse cached metric results after changing the reference, plan or
capture; retain the full-coverage gate regardless of per-case caching.

The demo disables SDK telemetry, automatic dotenv loading and version warnings
before import. Use a fresh, unsigned-in project with no API keys, no cloud
upload and no tracing. Verify your own environment's data handling before
using real evidence. Tests used a socket-connection block; no network call
was needed at evaluation time. Installation of dependencies requires network
access. See [DeepEval data privacy](https://deepeval.com/docs/data-privacy).
This test checks exact identifiers and time eligibility; it cannot prove
textual entailment, source authenticity, access rights or causal evidence use.

From source checkout, optional test:
```sh
DEEPEVAL_TELEMETRY_OPT_OUT=1 DEEPEVAL_DISABLE_DOTENV=1 python -m pytest -q tests/test_deepeval_recipe.py
```
