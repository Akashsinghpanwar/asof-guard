# Detect citations that were never supplied to the model (development)

An answer can cite the exact eligible source ID and still misrepresent
how it was produced. The ID may have been memorized, guessed or copied
from earlier state, while the actual prompt contained another edition.
Version-aware evaluation should check both historical eligibility and
exact membership in the independently captured input context.

This is particularly relevant when newer amendments and old clauses
compete during retrieval; for example, a [public LightRAG feature request](https://github.com/HKUDS/LightRAG/issues/3037)
describes obsolete and amended clauses being ranked together. AsOf Guard
does not implement LightRAG amendment precedence or solve legal questions.
This example only adds a deterministic test for emitted version IDs.

## Capture two independent files

Keep the existing observations JSON (query and actual emitted response).
Separately, at the application boundary after retrieval, filtering,
reranking and any payload compression, record IDs for the actual versioned
sources made available to the candidate. For a single context per query,
deduplicate repeated occurrences of one version ID:

```json
{
  "corpus_sha256": "<trusted corpus digest>",
  "contexts": [
    {"case_id": "<trusted query ID>", "source_ids": ["refund-v1"]}
  ]
}
```

The capture must belong to the **same execution** as observations.
Never reconstruct context from the model's claimed citations or the
evaluator's expected sources. For multistep agents, define and audit
what evidence the answering model actually receives; this adapter is
not a trace authenticator and cannot infer message-specific visibility.

```sh
asof-guard context-suite corpus.json observations.json contexts.json > context-report.json
```

Python: `grade_context_suite(corpus, observations, contexts)`. It always
requires complete coverage in both files. Use the original `--plan` and
`--limit` if running an explicit query scope. Duplicate IDs, malformed
records and stale corpus hashes are invalid. Missing context (even for
abstentions), extra context rows, missing observations or newly invalid
citations fail the global gate.

The report preserves the ordinary value/evidence result as
`base_passed` and adds `citations_in_context`, missing context IDs and
`CITATION_NOT_IN_CONTEXT` diagnostics. A source ID may be present in context
but still be the wrong vintage, so ordinary evidence validation remains
mandatory. An empty citation list has vacuous membership when the context
was captured; normal response grading still rejects answers with no
citations. This does not establish semantic entailment, content integrity,
source authenticity, causal use of retrieved material or data authorization.
Keep reports and capture files private if they contain sensitive facts.

## Gate a CI build with JUnit (development)

```sh
asof-guard context-suite corpus.json observations.json contexts.json --format junit > context-report.xml
```

The CLI exits 0 only if both files cover the exact query scope and every
observed answer passes the ordinary evidence check plus context membership.
Exit 1 denotes a failing gate; exit 2 denotes invalid input. The XML counts
response checks and separate missing/unexpected coverage checks, so failure
totals may exceed the number of failed responses. Properties record the
ordinary pass count, combined pass count and both coverage summaries. Raw
source IDs, answer values and queries are omitted; unexpected capture IDs are
hashed. Treat reports as sensitive even so.

In the reusable GitHub Action from the **development checkout** (not the
released v0.2.0 action), add the `contexts` input:

```yaml
- uses: ./  # when the AsOf Guard source is checked out at the action location
  with:
    corpus: corpus.json
    observations: observations.json
    contexts: contexts.json
    report: context-report.xml
```

In a consuming repository, replace `./` with the audited commit reference
for the AsOf Guard action. The `query-plan` and `limit` inputs work as
before. Context mode is an absolute gate; it cannot be combined with
`baseline` (incremental value/evidence-only comparison). Providing both
is an error, never a fallback to a weaker gate. Artifact upload can use
`if: always()` to retain reports from failing but well-formed runs.
The action does not overwrite a previous report.

## Counterfactual replay

```sh
python -m examples.context_replay
python -m examples.context_replay --corpus examples/pep719/corpus.json
```

The scripted correct answers are deliberately held fixed while the
independent toy retrieval context is switched between date-aware and
latest-version retrieval. This simulates a candidate emitting an eligible
citation despite not seeing it. It is a controlled counterfactual, not
observed LLM behavior.

| Fixture | Ordinary full passes (both modes) | Latest context membership + ordinary gate | Eligible context + ordinary gate |
| --- | ---: | ---: | ---: |
| Synthetic | 36/36 | 20/36 | 36/36 |
| Archived PEP 719 | 132/132 | 84/132 | 132/132 |

64 of 168 fixed responses fail the additional check in the deliberately
inconsistent context condition. No model calls or claims of real-world
failure rates. The regression exercises both directions: valid membership
alone cannot rescue wrong-date answers, and a correct eligible answer
cannot rescue a missing citation in the captured context.
