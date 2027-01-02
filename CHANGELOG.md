# Changelog

## Unreleased

- Return an explicit failure exit code from downloaded policy tests even under Python optimization; document explicit regression gates in SDK examples.

- Expand the browser own-answer tester to exact text as well as numeric values, with locally downloadable safely quoted Python tests.

- Demonstrate physical snapshot history versus source-publication history with real embedded LanceDB and exact pre/postfilter replay.

- Refresh the Colab quickstart to the released v0.6.1 wheel and demonstrate uncited future and obsolete same-fact context with fixed correct answers.

- Exercise Python 3.14 in the core CI matrix and installed CLI smoke; optional integrations retain their separate tested runtimes.

- Make the external JSON, JSONL (including nested provider response text), and CSV JSON-cell decoder reject structures deeper than 64 containers before decoder hooks. This keeps depth errors and sensitive nested keys out of malformed-input diagnostics across Python versions.

- Add an optional Mem0 2.2.1 rank-stage replay with planted scores and eight historical boundaries: filtering after top-1 can lose eligible candidates, while filtering both dates before ranking preserves them. No model or live memory store.

- Require an actual boolean for the SDK completeness policy, so a null or numeric configuration value cannot silently select a partial suite.

- Reject direct SDK integers exceeding the interpreter’s active JSON decimal-conversion limit at record, grade and capture validation, rather than returning observations that fail at serialization.

## 0.6.1 (early alpha)

- Prepare package-index metadata with absolute documentation links and an offline quickstart; distribution requires separate maintainer approval.

- Suppress chained callback and response/context validation messages in ordinary `CaptureError` tracebacks while retaining the failing case ID and reason; this is not complete log redaction.

- Add aggregate-only Markdown for repeated answer/citation gates, with explicit incomplete coverage and stability counts but no query data, identifiers or digests. JSON remains the default.

- Preflight historical manifest audits using only knowledge dates through their inclusive cutoff; future knowledge boundaries no longer consume the audit case budget. The full delta plan remains unchanged.

- Treat JSON and CSV cells exceeding the JSON decoder nesting limit as invalid input (CLI exit 2, no report or traceback), rather than a failed graded observation.

## 0.6.0 (early alpha)

- Optional same-fact context eligibility gate across absolute, paired, repeated and GitHub Action checks; detects already-known obsolete or not-effective target-fact evidence, without changing default background policy.

- Import Chat Completions Batch output with endpoint-bound query IDs and strict single-choice completed-text validation; retain independent context pairing and backward-compatible Responses batch IDs.

- Add an eight-case synthetic memory replay, known-history counterfactual and two-policy interactive walkthrough; independently graded frozen refund and PEP 719 fixtures retain all ordinary answers while exposing deliberately ineligible context.

- Add a public demo sharing preview and v0.5.0 pinned no-Git repeated-context walkthrough.

- Add an offline Git history replay showing why commit timestamps and all-ref search cannot replace independent publication history; the strict context gate detects unpublished drafts even with correct citations.

## 0.5.0 (early alpha)

- Clarify the pinned v0.4.0 direct GitHub Action entry points, add action branding and document optional Marketplace release review.

- Repeated context gate offers aggregate-only Markdown for CI, showing both coverage scopes and intermittent failures without raw identifiers or digests.

- Document tested project-local skill installation for Codex and Claude Code using a pinned skills CLI and skill commit, with telemetry disabled.

- Repeated context SDK and CLI gates require distinct paired capture IDs and complete observation/context coverage; one planted future leak fails the strict gate despite 108/108 ordinary passes.

- Portable Agent Skill guides local historical-citation audits with the published v0.4.0 wheel, independent reference data, complete coverage and optional strict context checks.

- Simplify onboarding and pin the strict CI starter to the published v0.4.0 wheel checksum and matching release action rather than an unreleased source checkout.

- Paired answer and context regression gates refuse a duplicated tagged baseline acquisition as the candidate, even when both internally valid pairs would otherwise report no regressions. Untagged legacy comparisons remain supported.

- Repeated-trial grading refuses duplicated acquisition IDs, with optional strict ID coverage in the SDK and CLI; the offline replay demonstrates separately tagged captures.


## 0.4.0 (early alpha, 2026-12-31)

- Windows installed CLI smoke job exercises Unicode paths, legacy stdout encoding, distinct exit codes, and both context demonstrations outside the checkout.

- CLI output documents are UTF-8 regardless of host stdout encoding, preserving multilingual evidence in redirected JSON and consistent XML/Markdown reports.

- Context replay examples and installed demos now capture serialized retrieval cards separately from scripted answer IDs; a fabricated-citation regression proves the trace cannot silently adopt the answer.

- Copyable multi-fact document edition recipe tests wrong sibling claims, document-only citations, future sibling context and removed cards even when values match.

- Optional Ragas ID-based retrieval evaluation and paired strict knowledge regression example distinguishes earlier background from future context with unchanged retrieval metrics.

- Optional TempoEval complement example distinguishes focus-year precision, gold-ID recall and strict knowledge eligibility on three controlled synthetic contexts.

- Copyable strict pytest regression checks independently serialized model inputs for both frozen fixtures, with matching capture IDs and deliberately failing future-context counterfactuals in CI.

- Runnable offline Responses Batch context replay writes separate serialized input, context-log and provider-shaped outputs for both frozen fixtures; full CLI tests detect planted future evidence and refuse cross-run pairs.

- Verify locally built distribution contents byte-for-byte against tracked files, include the cross-project SVG, and replay the source archive independently of the Git checkout in CI.

- Playground deep links restore exact public fixture cases and context modes, with earlier quickstart links and actual Chromium checks at desktop and mobile widths.

- Offline Responses Batch plans optionally bind custom IDs to an acquisition-time capture ID and exact query scope; imports reject retroactive binding and cross-run/scope joins before independent context grading.

- Tagged external JSONL answer and independent context assembly with strict acquisition-time capture identity, custom scopes, redacted malformed-row diagnostics and missing coverage preserved.

- Copyable strict development starter with immutable SDK/action pin, deliberately planted uncited future evidence, mixed-run refusal, and redacted CI reports.

- Independent synchronous/async answer capture accepts opaque run IDs; actual OpenTelemetry context export binds the same acquisition-time ID, with valid cross-run file pairs rejected even when answers are identical.

- Optional opaque capture IDs bind independently captured answer/context files and refuse mixed runs; strict SDK, CLI and CI action options plus redacted binding status.

- Bundled one-command strict knowledge demo with serialized context IDs, fixed scripted answers, actual clean/contaminated gate results and installed-wheel CI smoke.

- Offline playground illustrates uncited future evidence with independent membership and strict knowledge badges, both frozen fixtures and actual Python-graded results.

- Strict knowledge-availability policy now supports paired regression comparisons and the composite action; complete captures, independent knowledge transitions and redacted reports.

- Optional context knowledge-availability gate refuses unknown and not-yet-known evidence IDs, including uncited records, with redacted CLI reports and two frozen counterfactual replays.

- Actual Haystack BM25 and PromptBuilder replay, with exact two-clock metadata filters and independently captured rendered context IDs on both frozen fixtures.

- Paired model-context and evidence regression gate in the composite action: four independently captured files, complete trusted scope, fail-closed configuration and optional redacted Markdown/JUnit reports.

- Optional composite-action Markdown report for complete ordinary/context gates, using the same graded result as JUnit with distinct no-overwrite workspace paths.

- Redacted context Markdown reports with separate observation/context coverage, ordinary vs combined counts, issue summaries and unchanged gate exit codes.

- Colab quickstart installs published v0.3.0 and teaches independent context membership capture with a fixed-answer contrast.

- Joint released v0.3.0 context and originating-call coverage quickstart; independently installed wheels replay all 168 fixture cases in CI.

- Copyable v0.3.0 context-aware starter: complete capture pairs, immutable action and wheel, deliberate missing-context failures in CI.

- Primary no-Git quickstart now installs verified v0.3.0 and exercises both demos in CI.

## 0.3.0 (early alpha, 2026-12-29)

- Installed CLI context demo holds scripted answers fixed while comparing actual simulated model-facing evidence IDs, with text/JSON output and package smoke tests.

- Real local Qdrant retrieval with paired context capture after JSON serialization; tests wrong-date retrieval and lost source IDs while holding scripted responses fixed.

- Actual OpenTelemetry SDK in-memory context trace replay with run-scoped IDs, duplicate/missing coverage and dropped/altered attribute checks.

- Paired synchronous and bounded async context capture APIs snapshot independent context IDs alongside each response, preserving exact case identity and refusing partial captures.

- Offline interactive playground adds a context-membership counterfactual with actual Python-graded fixed answers and switchable context IDs.

- Context projection replay with actual released ToolSlice, preserving evidence-card IDs after serialization and detecting lost IDs even when every ordinary scripted response passes.

- Context membership gate supports JUnit reports and reusable CI action with exact observation and context coverage, redacted diagnostics and no fallback to the incremental baseline gate.

- Independently captured context membership gate detects eligible citation IDs absent from the actual model input, with complete coverage for both traces and observations.

- Optional baseline input for the reusable CI action and incremental comparison JUnit reports; fail new value/evidence regressions and incomplete coverage without masking absolute pass counts.

- Real LlamaIndex in-memory vector retrieval example with two-clock metadata filters, actual node identities and complete synthetic/archive replays.

- Import complete dated fact snapshots into half-open knowledge intervals, rejecting changed or reappearing immutable source IDs.

- Offline Responses API batch output adapter: corpus/run-scoped IDs, exact trusted query join, strict refusal and provider-error handling.

- Export only missing external batch queries after strict validation; resume interrupted captures without filtering on response quality.

- Reproducible two-project integration tests exact citation preservation under ToolSlice projection, using both published v0.2.0 packages.

- Exact repeated-trial coverage and per-query value/evidence stability reports; every planned trial must pass.

- Frozen-cutoff manifest history audit catches accidental changes to historical reference decisions, independently of candidate responses.

- Targeted two-snapshot query planning preserves old and new version boundaries, including removed facts.

- Copyable GitHub Actions starter kit tested against the published v0.2.0 release.

- Per-citation local debugging with actual emitted IDs, shared eligibility diagnostics and exact version intervals.

- Reusable GitHub composite action supports exact custom query-plan coverage with scoped JUnit diagnostics.

- Explicit query-only plans for curated regression queries, enforced through capture, assembly, suite coverage and paired comparison.

- Actual Qdrant local-mode vector queries with two-date payload filtering and complete synthetic/archive replays.

- Warm-cache regression replay across both boundary orders; incomplete cache keys leak future or stale evidence despite correct retrieval.

- Offline corpus audit with exact boundary-query counts, ambiguity diagnostics and an opt-in strict ambiguity gate.

- Self-contained installed CLI demo with bundled synthetic fixture; actual retrieval comparison in text or JSON without a source checkout.

- Actual SQLite FTS5 ranking example exposes false abstentions from filtering after top-k; 168 boundary queries and ambiguity tests.

## 0.2.0 (early alpha, 2026-12-28)

- Assemble unordered external JSONL batches by trusted corpus digest and case ID; reject mismatched, duplicate or invalid records and retain missing-case coverage.

- Query-only boundary export for external runners; capture and coverage preflight no longer compute unused gold labels.

- Optional disjoint answer/abstention decoder target in the local integer fixture.

- Export a stricter, provider-neutral answer/abstention generation schema;
  retain existing grading diagnostics and replay archived invalid completions.

- Local llama.cpp-compatible structured model-output example, bounded smoke/full capture and strict errors.

- Tested Promptfoo Python adapter and strict coverage verifier for exported evidence regressions.

- Typed Parquet copies preserve exact PEP query dates and case IDs in dataset loaders; linked public Hugging Face mirror.

- Portable PEP 719 query-only and separate gold JSONL exports for other evaluation harnesses.

- Immutable fact index avoids scanning unrelated facts during decision and
  boundary generation, with full-scan parity and deterministic work tests.

- Optional pytest integration example and passing/failing CI checks.

- Aggregate Markdown evidence and coverage summaries with unchanged CLI exit codes.

- Strict CSV-to-corpus CLI import with explicit JSON scalar values and matching snapshot digest.

- Document activation and rollback acceptance-test example with episode-level evidence.

- Local SQLite retrieval tutorial with actual SQL replay and scalar-preservation tests.

- Paired complete-suite comparison gate for newly failing value/evidence checks.

- Optional LangChain Runnable integration tutorial and real SDK CI smoke test.

- Bounded async capture adapter with deterministic order and failure cancellation.

- Offline interactive evidence playground generated from actual evaluator results.

- Complete archival replay comparison and pinned composite-action example.

- GitHub composite action for complete-coverage JUnit regression checks.

- Real archived public-domain PEP 719 source snapshots and a provenance verifier.

## 0.1.0 (initial alpha)

- Deterministic two-clock evidence validation with explicit calendar-day
  effective and knowledge intervals, fail-closed ambiguous/missing evidence,
  strict scalar and source-ID checks, and immutable corpus snapshots.
- Boundary fixture generation, stable case IDs and corpus SHA-256 digest.
- Suite grading with exact coverage enforcement and JUnit-style XML output.
- Synchronous callback capture adapter for existing RAG/agent applications.
- Reproducible offline synthetic retrieval example (36 boundary queries).
- Dependency-free runtime, MIT license, Python 3.10–3.13 CI.

Known limitations: structured scalar facts and exact citation IDs only;
no semantic entailment, source-authenticity verification, LLM inference,
or reconstruction of missing version history. Synthetic examples are not
a benchmark of model accuracy in production.
