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
| `asof_guard.run_id` | Explicit evaluation execution identifier |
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
array is distinct from no span. The supplied observations must come from
the actual same application run; run identifiers and fingerprints are not
authentication, and the adapter does not prove causal use or entailment.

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
capture fails.

Integrate the returned contexts with
[context regression and JUnit CI](CONTEXT.md). For production, choose the
correct context boundary, review retention and access controls, and ensure
the evaluation run records all designated spans without sampling them
away. Source IDs and derived digests can be private; the example does not
send them to a telemetry service.

Reference: [OpenTelemetry Python SDK trace exporters](https://opentelemetry-python.readthedocs.io/en/stable/sdk/trace.export.html).
