# Regression-test date-filtered RAGFlow retrieval (offline recipe)

A retrieval filter can return a correct citation **and** an extra ineligible
chunk. Test the context actually packed for the model, not just its answer.

RAGFlow's [retrieval HTTP API](https://ragflow.io/docs/http_api_reference#retrieve-chunks)
supports document metadata conditions and returns chunks with dataset, document
and chunk IDs. [Metadata management](https://ragflow.io/docs/v1.1.0/metadata_management)
describes configuring those fields. Use independently reviewed effective
and publication dates; ingestion/update timestamps are not substitutes.
The historical RAGFlow reports [#16841](https://github.com/infiniflow/ragflow/issues/16841)
(date extraction and sorting request) and [#16832](https://github.com/infiniflow/ragflow/issues/16832)
(date filtering report, closed) motivate this example. This is **not** a fix
for RAGFlow or evidence of a defect in its current version.

## Run the synthetic replay

From a checkout, install the [published v0.6.0 wheel](../README.md#try-v060-in-30-seconds)
in a clean environment, or use the checkout itself:

```sh
python -m examples.ragflow_context_demo --mode clean
# Exit 0

python -m examples.ragflow_context_demo --mode faulty
# Exit 1
```

The fictional dataset has a refund policy corrected without changing the
amount, and a later support policy. The app's scripted answer reads only
the serialized cards, not the evaluator's expected answer. We deliberately
inject three faults in the replayed **response-shaped** payloads:

- An extra future refund revision alongside the correct historical one.
- An extra obsolete refund revision alongside its corrected replacement.
- A future support chunk returned despite no eligible records.

| Synthetic runs (4 queries each) | Clean | Planted faults |
| --- | ---: | ---: |
| Correct values and citations | 4/4 | 4/4 |
| Citation membership | 4/4 | 4/4 |
| Known-by-cutoff context gate | 4/4 | 2/4 |
| Same-fact eligibility + knowledge gate | 4/4 | 1/4 |

The tighter policy is appropriate only when you promise to exclude all
ineligible same-fact context. An app intentionally showing old revisions
as background may prefer the knowledge gate. The sample prints aggregate
counts; the local SDK report has more diagnostic detail.

## Adapt it to an application you control

1. Independently review each immutable fact-version, its effective
   interval, its publication/knowledge interval, and the exact source
   chunks. The toy registry uses
   `(dataset_id, document_id, chunk_id) -> (source_id, UTF-8 content SHA-256)`.
   Do not derive this registry or expected labels from the candidate's
   retrieval response. This small recipe assumes each chunk represents
   one fact-version; split or explicitly map multi-fact content first.
2. Configure metadata-based retrieval in your RAGFlow instance. If you
   use ordinary source chunks, set `include_knowledge_compilation: false`
   (current HTTP docs); compiled or rewritten text requires its own
   independently reviewed mapping. Do not assume every hit meets filters.
3. At the model boundary, validate the successful retrieval envelope and
   pack the **actual** selected chunks with `pack_chunks(payload, registry)`.
   The recipe checks all presented chunks, refuses unknown or duplicate
   chunk identities and unexpected content hashes, and preserves every
   chunk in order. The documented `total` can exceed returned chunks
   (pagination); this is not a complete-index retrieval audit.
4. Pass the packed content to your application/LLM and independently
   capture `context_ids(packed)` from those exact bytes. Do not derive IDs
   from citations. If you rerank, transform, truncate, append memory,
   or fetch more pages afterward, capture at the final boundary instead.
5. Return structured output plus the independently captured IDs from
   the same callback. Use `capture_context_suite` and
   `grade_context_suite(..., require_capture_id=True, require_known_context=True)`
   with the same trusted scope. Enable `require_eligible_fact_context=True`
   only when the stronger policy is intended. See [context guide](CONTEXT.md).
   The example's `replay` function shows this exact SDK sequence.

The replay **does not** start a RAGFlow server, authenticate, execute a
retrieval query, verify filter semantics, infer dates from documents, or
call a model. It validates the documented JSON shape subset and the AsOf
Guard gate using original synthetic data. Content digests/IDs catch
accidental mismapping, not malicious tampering or proof of actual input.
Use the real integration to validate your own RAGFlow version, filters,
and complete model context; never confuse this scripted replay with
accuracy, recall, or production measurements.
