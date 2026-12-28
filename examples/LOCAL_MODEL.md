# Capture actual local LLM responses with AsOf Guard

The [local model example](local_llm_demo.py) sends the existing synthetic
refund fixture's retrieval context to a **user-started llama.cpp-compatible
server on loopback**. It is not another deterministic model substitute.
The returned JSON is the actual model completion, including the exact
source IDs it emitted. A malformed, unfinished, or failed response aborts
capture rather than becoming an artificial abstention.

Two retrieval policies select one real source card or none:

- **effective-only**: choose the most recently published card matching the
  requested effective date, without checking the knowledge cutoff.
- **as-of**: require both effective-date and knowledge-date eligibility
  before selecting a single card. No gold answer or gold eligibility label
  is passed to the model.

The same prompt asks the model to use the provided card and respect both
intervals. The point is to test a whole retrieval-to-response path: even
correct retrieval does not guarantee the model will return a correct
answer or citation. A schema-constrained completion ensures syntax only,
not factual correctness.

## Run it

Install a local CPU-capable [llama.cpp](https://github.com/ggml-org/llama.cpp)
runtime and download the model of your choice. For example, the
[Qwen2.5-0.5B-Instruct GGUF model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF)
can be run with:

```sh
llama-server --host 127.0.0.1 --port 8097 --alias asof-local \
  -m /path/to/qwen2.5-0.5b-instruct-q4_k_m.gguf -c 2048 -t 4 -ngl 0 --parallel 1
```

Do not expose this unauthenticated server to a network. The Python adapter
uses only the loopback host, disallows HTTP redirects and disables proxy
routing for local requests. No credential or cloud model provider is
needed. Only the included synthetic fixture is sent.

In another terminal at the repository root:

```sh
python -m examples.local_llm_demo --mode as-of > local-asof.json
python -m asof_guard suite examples/corpus.json local-asof.json

python -m examples.local_llm_demo --mode effective-only > local-baseline.json
python -m asof_guard suite examples/corpus.json local-baseline.json
```

The default smoke test is six fixed boundary queries (January 1 with four
knowledge cutoffs, April 1 at March 15, and July 1 at June 1). This is a
declared subset of the complete 36-case generated matrix, not a model
benchmark. Use `--full` to capture every generated case for each mode,
then grade with `suite ... --require-complete`. Some models may fail the
structured response contract; capture then exits 2 without emitting an
incomplete suite. The smoke test intentionally does not enforce complete
matrix coverage.

## Diagnose invalid model outputs

A small model might return syntactically valid JSON that violates the
response contract (for example, an abstention with citations). Strict
capture deliberately aborts in that case. To preserve every actual attempt
for diagnosis, use the audit mode:

```sh
python -m examples.local_llm_demo --mode as-of --audit > local-asof-audit.json
python -m examples.local_llm_demo --mode effective-only --audit > local-baseline-audit.json
```

The audit contains the actual raw completion text, finish reason, query
identity, and either exact grade diagnostics or an explicit error. Invalid
outputs are not treated as abstentions and do not count as successful
value/evidence checks. The summary keeps every attempted query in its
denominator. Audit output is not a strict observations file; if any attempt
does not fully pass, this command exits 1 while retaining the report.
Use `--full --audit` for the entire generated matrix.

The model configuration is temperature 0, seed 42, 128 maximum generated
tokens, no streaming, and a JSON schema for status, nullable integer value,
and source IDs. A seed is not a guarantee of reproducibility across
runtimes and hardware.

The unit tests use a mock transport (no model download) to enforce
the request boundary, exact emitted citations, errors, and full coverage.
The real local-model test is manual because the model file is large and
the CPU run can take several minutes.


## Compare an optional disjoint decoder target

The default `--schema-mode broad` preserves the original reproduction.
Use `--schema-mode strict` to change only the fixture-specific JSON Schema:
one branch requires an integer answer and exactly one citation, the other
requires a null abstention and no citations. This target avoids the more
general schema's pattern and uniqueness features because decoder support
varies. It never embeds the expected value or source ID and cannot guarantee
evidence correctness. The retrieval policy, prompt, model, token limit,
seed and grading remain unchanged.

```sh
python -m examples.local_llm_demo --mode as-of --schema-mode strict --audit
```

The audit still evaluates actual emitted responses, not reconstructed
answers. A server may reject unsupported schemas; failed calls remain
failures in the audit. See [the general schema guide](RESPONSE_SCHEMA.md)
for a provider-neutral generation schema.

## Recorded local smoke test (27 Dec 2026)

A real CPU run used Qwen2.5-0.5B-Instruct Q4_K_M (Apache-2.0)
with llama.cpp release b13731. The exact public model and binary archive
hashes were verified before execution. The [provenance file](local_model_audit/provenance.json)
records source revisions, prompt settings and trial order. An initial
strict capture aborted in both modes; the audit then reran every one of
the same six preselected queries per mode with the same model, prompting
and decoding settings, on a fresh server.

| Retrieval policy | Attempted | Gradeable responses | Invalid contract | Full pass |
|---|---:|---:|---:|---:|
| Effective-date only | 6 | 2 | 4 | 0 |
| As-of (both clocks) | 6 | 2 | 4 | 1 |

All twelve model completions terminated normally and were syntactically
JSON. Eight contained an abstention status with a non-null value, violating
the structured response contract; three additional responses cited a
source while abstaining, which failed evidence grading. The one full pass
was the expected abstention when no eligible source was retrieved.
No answer-containing query passed for this small model and prompt.

This is a **negative result**, not a comparison of LLM quality or claim
that as-of filtering solves generation. It shows why a syntactically valid
response and eligible retrieval context do not guarantee a valid answer.
The grader catches contradictory response fields instead of counting them
as successes. The model's exact emitted source IDs and text are recorded
without repair in [as-of.json](local_model_audit/as-of.json) and
[effective-only.json](local_model_audit/effective-only.json).

To recompute the exact results with no model download or network:

```sh
python -m examples.verify_local_audit examples/local_model_audit/as-of.json
python -m examples.verify_local_audit examples/local_model_audit/effective-only.json
```

Do not generalize the six synthetic boundary cases to deployed systems or
other models. The results are not a statistically representative benchmark,
and a different prompt, model, schema or decoding setup could change them.

## Paired decoder audit (28 Dec 2026)

Re-ran both retrieval policies using the same verified Qwen2.5-0.5B GGUF
and llama.cpp archive. Each of the four conditions used the same six
preselected queries. Within each retrieval policy, **only the decoder
schema changed**. The exact broad completions reproduced the prior
recording. All 24 actual completions finished normally.

| Decoder target | Retrieval | Valid strict structure | Gradeable | Full pass |
|---|---|---:|---:|---:|
| Broad | Both clocks | 1/6 | 2/6 | 1/6 |
| Broad | Effective-only | 0/6 | 2/6 | 0/6 |
| Disjoint | Both clocks | 6/6 | 6/6 | 1/6 |
| Disjoint | Effective-only | 6/6 | 6/6 | 1/6 |

The disjoint target prevented contradictory output structures in these
12 attempts, but **every strict completion abstained**. All ten
answerable attempts under that target still failed exact-value and
evidence grading. The two passing abstentions were the no-evidence
case in each retrieval condition. Formatting compliance improved from
1/12 to 12/12 under the fixture-specific schema while full passes moved
from 1/12 to 2/12. Do not equate valid JSON with useful answers.

Original broad and strict completions and the exact settings are archived
in [local_schema_audit/](local_schema_audit/). The same offline verifier
regrades them without inference:

```sh
for schema in broad strict; do
  for mode in as-of effective-only; do
    python -m examples.verify_local_audit examples/local_schema_audit/$schema-$mode.json
  done
done
```

The regression test also checks the archived outputs against the disjoint
schema using an optional JSON Schema validator. This is a single small
synthetic smoke test, not a general estimate of constrained decoding
accuracy. Order and server cache effects were not randomized or controlled
across runs; other models, prompts and decoders can behave differently.
