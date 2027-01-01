---
name: asof-guard
description: Audit historical answers from a RAG chatbot or AI agent against dated reference facts and exact citation IDs; catch stale or future revisions, missing test cases, and future evidence in actual model context. Use when testing date-sensitive answers or regressions, not for general fact-checking of prose.
---

# Historical evidence audit

Use AsOf Guard when a question has both a date the fact applied and a cutoff
for what information was available then. For example, a chatbot cites a
March correction when answering a February question, even though both
documents say "30 days." Grade the answer and its citation separately.

## Install or try without user data

Use a fresh Python 3.10+ virtual environment for the published early alpha
when installation is authorized. Do not change a project's dependencies
without its owner's permission. No API key or LLM judge is needed.

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.0/asof_guard-0.6.0-py3-none-any.whl#sha256=c0ef359ac1ab4f0c249f5ab124a456d7f89a252e45f02b247db49963113ec3cb'
asof-guard demo
asof-guard demo --knowledge
```

The demos replay scripted fixtures, not real LLM accuracy. A user can also
[try the offline-fixture browser demo](https://akashsinghpanwar.github.io/asof-guard/)
without installing anything.

## Audit the user's existing test data

1. Find the authorized, independently maintained reference manifest, not a
   model's claimed facts. Keep it local. Each scalar fact version needs a
   unique source ID, effective interval, and interval when it was known. Use
   ISO calendar dates and half-open intervals; an omitted end means open-ended.
   Example two revisions (save as `corpus.json` for a toy test only):

   ```json
   [
     {"source_id":"old","fact":"refund_days","value":30,
      "effective_from":"2026-01-01","known_from":"2025-12-01","known_to":"2026-03-15"},
     {"source_id":"corrected","fact":"refund_days","value":30,
      "effective_from":"2026-01-01","known_from":"2026-03-15"}
   ]
   ```

   Do not infer or fabricate missing dates, claims, IDs or historical documents.
   If a trusted manifest is unavailable, explain that the audit is blocked;
   demonstrate the synthetic example separately if useful.

2. Use the full query-only export or an explicitly approved frozen query plan.
   Do not send reference answers or labels to the candidate. The export contains
   case IDs, fact keys, dates and corpus digest, not expected answers.
   Run the actual read-only application only if authorized; otherwise work
   with existing captured records and report coverage. Never trigger paid
   calls, upload private manifests, or run mutating application tools
   merely to complete an audit.

   ```sh
   asof-guard cases corpus.json --queries-only > queries.json
   ```

3. Preserve actual emitted citations. For each exported case, log one JSONL
   record containing the exported `corpus_sha256`, exported `case_id`, and the
   **actual** response object. Response shape:
   `{"status":"answer","value":30,"source_ids":["old"]}`; or
   `{"status":"abstain","source_ids":[]}` when the application abstains.
   Never fill missing cases or replace citations with gold IDs. Assemble any
   unordered records and require complete coverage.

   ```sh
   asof-guard assemble corpus.json responses.jsonl > observations.json
   asof-guard suite corpus.json observations.json --require-complete --format markdown
   ```

4. If there is an actual independently captured context log from the same
   run, use the strict gate. Capture visible source IDs from actual serialized
   model inputs, not from the answer or retrieval candidates that never reached
   the model. The observations and contexts must share a fresh opaque
   acquisition-time ID. For separate tagged JSONL exports, assemble both tagged files (do not
reuse an ordinary untagged assembly). Follow the
   [capture format guide](https://github.com/Akashsinghpanwar/asof-guard/blob/v0.6.0/examples/QUERY_ONLY.md).
   Do not add IDs retrospectively to unrelated files.

   ```sh
   asof-guard context-suite corpus.json observations.json contexts.json --require-known-context --require-capture-id --format markdown
   ```

   Use the [strict starter](https://github.com/Akashsinghpanwar/asof-guard/tree/v0.6.0/examples/strict_starter)
   when wiring a new read-only application callback. If a context log is
   unavailable, run only the ordinary evidence gate and explicitly say context
   exposure is unverified.

   If the application promises to send only the eligible revision of the
   queried fact, v0.6.0 also supports the optional
   `--require-eligible-fact-context` policy. This rejects already-known but
   ineligible same-fact versions as well as unknown or future context.
   Choose this policy only when it matches the application contract; see the
   [v0.6.0-compatible eligible-context example](https://github.com/Akashsinghpanwar/asof-guard/tree/fbc037df6237e4f60a871a9b0faa55a4702d1ff4/examples/eligible_starter).

5. For release comparisons, freeze the trusted baseline before the new run
   and use independent acquisitions on the same scope. This can permit
   pre-existing failures: never describe "no new regressions" as "all passed."

   ```sh
   asof-guard compare-context corpus.json baseline-observations.json baseline-contexts.json observations.json contexts.json --require-known-context --require-capture-id --format markdown
   ```

## Report and stop

- Exit 0: the requested gate passed; report counts and which gate ran.
- Exit 1: coverage or grading failed; show the relevant failure category and
  what evidence or application change to investigate. A correct scalar can
  still have a wrong citation.
- Exit 2: invalid input/contract; do not treat missing output as a pass.
- Preserve the original baseline, scope, and failure results. Do not rerun
  until passing or silently change the cutoff. Use fresh output files.
- Share aggregate or redacted reports only unless the user has authorized
  disclosure of underlying data. Do not claim source authentication, semantic
  entailment, proof of model use, or general accuracy from these tests.

See the [v0.6.0 developer guide](https://github.com/Akashsinghpanwar/asof-guard/blob/v0.6.0/GUIDE.md)
for exact schemas, scoped query plans and provider integrations.
