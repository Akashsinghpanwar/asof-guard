# Capture actual evidence IDs with OpenTelemetry

Many AI applications already have request traces. Those traces are useful
for version-aware evidence regression only if they record the sources
actually supplied to the candidate, rather than the retrieval results before
filtering, or the citation guessed by the model.

This development example uses the actual OpenTelemetry Python SDK with an
in-memory span exporter. It defines an explicit application-level span
convention, **not** a standard GenAI semantic convention or generic OTLP
parser. The application assigns an evaluator-owned case ID and run ID,
takes the evidence ID list at its actual input boundary, and records it
without raw document text or answer values:

| Span attribute | Meaning |
| --- | --- |
| `asof_guard.run_id` | Unique 32-character lowercase hex capture ID |
| `asof_guard.corpus_sha256` | Independently maintained corpus digest |
| `asof_guard.case_id` | Trusted query identity, not model output |
| `asof_guard.context_ids` | Deduplicated actual visible source IDs |
| `asof_guard.context_sha256` | Fingerprint of the original ID array |

`span_attributes(corpus, query, run_id, ids)` creates these attributes
before the SDK can truncate them. `contexts_from_spans(corpus, spans,
run_id=...)` converts ended spans back to the context-suite input.
The helper refuses duplicate, mixed-run, dropped or malformed attributes
and mismatching ID-array fingerprints. It ignores unrelated span names.
Missing or unexpected cases remain visible to the complete-coverage gate,
rather than being silently treated as abstentions. An empty recorded ID
array is distinct from no span. The development helper now exports the validated span run ID as the
context artifact's `capture_id`. Bind the independently collected answers
at the moment of acquisition with `capture_suite(..., capture_id=run_id)`
(or `capture_suite_async`). Grade with `require_capture_id=True` so even a
separately valid context export with the same corpus and cases refuses
a cross-run join. Generate a new opaque ID per execution, never reuse a
label like "nightly" or add tags retrospectively. Run identifiers and
fingerprints are not authentication; the adapter does not prove causal use
or entailment.

```python
from uuid import uuid4
from asof_guard import capture_suite, grade_context_suite
from examples.otel_context_demo import contexts_from_spans

run_id = uuid4().hex
# Your respond function records the actual input boundary span using
# span_attributes(corpus, query, run_id, actual_ids), then returns the answer.
observations = capture_suite(corpus, respond, capture_id=run_id)
contexts = contexts_from_spans(corpus, exporter.get_finished_spans(), run_id=run_id)
report = grade_context_suite(corpus, observations, contexts, require_capture_id=True)
```

Both exports should retain their acquisition-time IDs. The redacted
report only includes the matching status, not the ID.

## Reproduce the real SDK fixture

```sh
python -m pip install . opentelemetry-sdk==1.46.2
python -m examples.otel_context_demo
python -m examples.otel_context_demo --corpus examples/pep719/corpus.json
python -m unittest discover -s tests -p test_otel_context_demo.py -v
```

The local provider uses an always-on sampler and the in-memory exporter only.
No collector, remote telemetry service, API key or model calls are used.
Spans are deliberately reversed before joining, and the scripted correct
responses are held fixed while the independently generated context changes.
This is a controlled counterfactual, not an observed model failure rate.

| Fixture | Ordinary passes | Eligible context combined | Latest context combined |
| --- | ---: | ---: | ---: |
| Synthetic | 36/36 | 36/36 | 20/36 |
| PEP 719 archive | 132/132 | 132/132 | 84/132 |

The 64 missed memberships are detected even though the ordinary responses
pass. Tests also deliberately remove one span, mix run IDs, duplicate a
span and force actual SDK attribute dropping. Each invalid or incomplete
capture fails. The replay also deliberately pairs independently valid
exports with different run IDs; `cross_run_pair_refused` is true for both
fixtures, even though the scripted observations have identical contents.
Matching same-run IDs are verified for each correct pairing.

Integrate the returned contexts with
[context regression and JUnit CI](CONTEXT.md). For production, choose the
correct context boundary, review retention and access controls, and ensure
the evaluation run records all designated spans without sampling them
away. Source IDs and derived digests can be private; the example does not
send them to a telemetry service.

Reference: [OpenTelemetry Python SDK trace exporters](https://opentelemetry-python.readthedocs.io/en/stable/sdk/trace.export.html).
