# AsOf Guard

**Your AI chatbot gave the right answer, but used the wrong document.**

AsOf Guard is a free, offline Python test toolkit for AI chatbots and agents
that answer questions from changing documents (RAG). It checks whether your AI
cited a version available on the requested date, not just whether its answer
looks correct.

```text
Customer:     What was the refund window on Feb 10, as known that day?
AI answer:    30 days (cites a policy revised on Mar 15)
Value:        PASS
Evidence:     FAIL — FUTURE_KNOWLEDGE
```

No LLM judge, API key, telemetry, or vector database required. MIT licensed;
early alpha with a dependency-free runtime.

**Choose your starting point:**

- [Start with a simple AI memory example](https://akashsinghpanwar.github.io/asof-guard/memory.html): why an assistant can remember a future update.
- [Try two real government notice editions](https://akashsinghpanwar.github.io/asof-guard/register.html): the date is right, the cited publication is from the future.
- [Try the interactive demo](https://akashsinghpanwar.github.io/asof-guard/) in your browser: no installation or account.
- [Run a 30-second Python demo](#try-v060-in-30-seconds): no Git or API key.
- [Test outdated policy cards in a chatbot](examples/eligible_starter/README.md): standalone SQLite example and CI configuration.
- [Add a strict test to your own project](examples/strict_starter/README.md): copy two files and a GitHub Actions workflow, using the published v0.4.0 release.
- [Use a custom DeepEval metric](examples/deepeval_recipe/README.md): independently captured evidence, no LLM judge.
- [Use the AI agent skill](skills/asof-guard/SKILL.md) to guide a local evidence audit in plain English.

Use it for versioned refund policies, internal manuals, historical reports or AI answers that must not use information from the future.

## Try v0.6.0 in 30 seconds

The [v0.6.0 early alpha](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.6.0) also rejects obsolete target-fact context when your application promises only eligible editions. The stronger policy is optional; defaults are unchanged.

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.0/asof_guard-0.6.0-py3-none-any.whl#sha256=c0ef359ac1ab4f0c249f5ab124a456d7f89a252e45f02b247db49963113ec3cb'
asof-guard demo
asof-guard demo --knowledge
```

See the [actual public-notice replay](examples/federal_register/README.md) for 14 right-value/wrong-edition cases in a controlled 48-case replay, and the [SQLite policy example](examples/eligible_starter/README.md) for the stronger context gate.

## Try v0.5.0 in 30 seconds

The earlier [v0.5.0 GitHub release](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.5.0) adds repeated strict context checks, distinct capture IDs, and aggregate-only CI summaries. Python 3.10+, no API key or Git checkout:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.5.0/asof_guard-0.5.0-py3-none-any.whl#sha256=a1f80af54c971c3a29c0f5610c992973d752d7679d8aa4d8abfbf189e7b5b4f6'
asof-guard demo
asof-guard demo --context
asof-guard demo --knowledge
```

The strict demo holds answers fixed: all 36 ordinary membership checks pass,
but only 6/36 strict checks pass when uncited future evidence is planted.
This is a controlled replay, not model accuracy. The new repeated-context
check detects a single planted leak across 108 scripted responses while all
108 ordinary answers pass. [Run the released repeated-context recipe without Git](examples/repeated/README.md#no-git-replay-with-the-published-v050-package).
The v0.4.0 starter and skill pins remain reproducible.

## Use the Python SDK

Paste this into a Python file or interpreter. Both revisions say 30 days,
but the correction was not known until March 15.

<!-- release-quickstart:start -->
```python
from asof_guard import Corpus, Query, grade

corpus = Corpus.from_json([
    dict(source_id="old", fact="refund_days", value=30,
         effective_from="2026-01-01", known_from="2025-12-01",
         known_to="2026-03-15"),
    dict(source_id="corrected", fact="refund_days", value=30,
         effective_from="2026-01-01", known_from="2026-03-15"),
])
query = Query.from_dict(dict(fact="refund_days",
                            effective_on="2026-02-10", known_on="2026-02-10"))
for source in ("corrected", "old"):
    result = grade(corpus, query, dict(status="answer", value=30,
                                      source_ids=[source]))
    print(source, result["value_ok"], result["evidence_ok"])
```
<!-- release-quickstart:end -->

```text
corrected True False
old True True
```

The third column checks the cited version, not the answer value.
[Try a 30-second ToolSlice + AsOf Guard example](examples/cross_project/README.md#try-both-released-packages-in-30-seconds)
to see how shrinking tool JSON can accidentally break evidence. The
[copyable CI starter](examples/starter/README.md) runs a complete boundary
replay with the released v0.3.0 context gate. The starter files were added
after that release; [download the tested starter snapshot without Git](examples/starter/README.md#get-the-starter-files).

These examples are scripted, not model-accuracy benchmarks.

**Included in v0.3.0:** `asof-guard demo --context` runs a second
offline comparison from the installed package, with identical correct
scripted responses:

| Model-facing evidence | Ordinary gate | With context check |
| --- | ---: | ---: |
| Both dates, IDs intact | 36/36 | 36/36 |
| Latest context | 36/36 | 20/36 |
| Both dates, IDs removed | 36/36 | 11/36 |

[Run the context demonstration](examples/CONTEXT.md#try-the-installed-context-demo).
The context demo is installed with the v0.3.0 wheel.

[Download v0.3.0](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.3.0) · [Open in Colab](https://colab.research.google.com/github/Akashsinghpanwar/asof-guard/blob/main/examples/quickstart.ipynb) · [Notebook source](examples/quickstart.ipynb) · [Full developer guide](GUIDE.md) · [Animated explanation](https://dev.to/akashsinghpanwar/your-rag-got-the-date-right-why-did-the-citation-still-fail-4577) · [Public benchmark dataset](https://huggingface.co/datasets/akash018/asof-guard-pep719)

## Why two dates?

An effective date tells you *when the fact applied*. A knowledge cutoff tells
you *which revision was available then*. A correction may be effective
retroactively, so the dates are not interchangeable.

![Archived Python 3.13 schedule replay: same May 8 value, October 9 citation fails a September 15 cutoff; date-aware September 7 citation passes. Latest-only passes 72 of 132 cases; date-aware passes 132 of 132.](docs/evidence-flow.png)

In the frozen Python release-schedule archive, 24 of 132 queries passed the
value check but failed evidence validation under latest-only retrieval.

| Offline fixture | Baseline full passes | Corrected full passes |
| --- | ---: | ---: |
| Synthetic refund policy | 15/36 | 36/36 |
| Archived PEP 719 (5 pinned revisions) | 72/132 | 132/132 |

[Reproduce the archive and inspect source provenance](examples/pep719/README.md).
These replays evaluate retrieval logic on specific frozen data, not LLM quality
or a general production failure rate.

## Use as an AI agent skill

Install the reviewed skill into your current project (Node.js 22.20+, using
the third-party [skills CLI](https://github.com/vercel-labs/skills)):

```sh
npx --yes skills@1.13.1 add https://github.com/Akashsinghpanwar/asof-guard/tree/5eeb52054f2cf84db5c6988ce9d51bdeb00b13d0/skills/asof-guard --skill asof-guard --agent codex claude-code --project --copy --yes --no-telemetry --no-config
```

This command installs the skill for both Codex and Claude Code in the current
project, not globally. To install for just one, supply only its agent name.
The CLI and skill revision are pinned; installation telemetry is disabled.
The command writes the skill files and a project lockfile. Alternatively,
copy the [reviewed skill folder](https://github.com/Akashsinghpanwar/asof-guard/tree/5eeb52054f2cf84db5c6988ce9d51bdeb00b13d0/skills/asof-guard)
manually into `.agents/skills/` (Codex) or `.claude/skills/` (Claude Code).

Restart the agent session and ask:

> Use the asof-guard skill to check whether my historical chatbot answers cite
> the correct document revision. Start with the offline demo, then identify
> what reference data and captured responses I need.

The [Agent Skills](https://agentskills.io/) format provides portable instructions,
not an automatic integration or a new model. The skill uses the released Python
wheel and tells the agent to leave private data local, avoid paid calls,
require independent reference evidence, and report missing coverage.
The installer discovered one skill and copied byte-identical files into both
project directories, with the pinned commit recorded in its lockfile.
This validates installation, not agent invocation behavior or model accuracy.

## Use it with your RAG pipeline

1. Export an independently trusted version manifest: fact key, scalar value,
   unique source ID, effective and knowledge intervals. If you have full dated
   manifests, [import complete snapshots](examples/SNAPSHOTS.md). For documents
   with several facts, [preserve separate fact-version IDs](examples/MULTIFACT.md).
2. Generate boundary queries, without giving gold labels to the candidate.
3. Capture the actual answers and emitted source IDs; gate releases on both
   value/evidence correctness and complete coverage.

```sh
asof-guard cases corpus.json --queries-only > queries.json
# Run your application for each query; save emitted responses.
asof-guard assemble corpus.json responses.jsonl > observations.json
asof-guard suite corpus.json observations.json --require-complete --format markdown
```

The [external batch guide](examples/QUERY_ONLY.md) shows the exact JSONL
format, a working offline runner, and [resume missing batch queries](examples/QUERY_ONLY.md#resume-an-interrupted-external-batch-development). For Python, use
[`capture_suite` or `capture_suite_async`](GUIDE.md#plug-your-existing-pipeline-into-the-boundary-suite)
with a read-only application callback. No gold labels are passed to it.
For downloaded Responses API batch results, see the [offline Batch adapter](examples/OPENAI_BATCH.md), including [Chat Completions Batch](examples/OPENAI_BATCH.md#chat-completions-batch-development) (development).
[Import separate JSONL context and answer logs with capture binding](examples/QUERY_ONLY.md#import-independently-logged-context-ids-with-a-run-binding-development) (development).
[Verify actual model-context citation membership](examples/CONTEXT.md), [bind capture IDs to prevent cross-run mixups](examples/CONTEXT.md#prevent-accidental-cross-run-file-pairing-development) (development), independently of version eligibility; [reject uncited future evidence](examples/CONTEXT.md#reject-uncited-future-evidence-development) (development; includes `asof-guard demo --knowledge`); [OpenTelemetry trace example](examples/OTEL_CONTEXT.md). [Redacted context Markdown reports](examples/CONTEXT.md#read-a-redacted-markdown-report-development) (development).
[ToolSlice + AsOf Guard v0.3.0 context replay](examples/cross_project/CONTEXT_PROJECTION.md) detects missing evidence IDs even when the scripted answer and citation pass.
For existing deployments with known failures, [gate only new regressions](examples/INCREMENTAL_CI.md), including [paired context membership](examples/CONTEXT.md#compare-releases-without-masking-new-context-failures-development) (development).
For strict knowledge leakage and cross-run binding, [copy the published v0.4.0 CI starter](examples/strict_starter/README.md).
Use a [custom query plan](examples/QUERY_PLAN.md) for exact coverage of
application-specific regression queries. [Explain individual citation failures](examples/EXPLAIN.md) with their exact version intervals. [Plan changed-manifest regressions](examples/delta/README.md), including removed facts. [Audit reference history](examples/HISTORY.md) before testing an updated index. [Gate repeated application trials](examples/repeated/README.md) to catch intermittent citation failures and, in v0.5.0, uncited future context leakage.

## Integrations and examples

| If you use… | Start here |
| --- | --- |
| GitHub Actions / CI | [Copyable v0.4.0 strict starter](examples/strict_starter/README.md), [direct composite action](GUIDE.md#add-a-ci-gate-with-the-github-composite-action) |
| Existing tests | [pytest](examples/PYTEST.md), [paired regression gate](GUIDE.md#compare-candidate-and-baseline-without-hiding-regressions) |
| Temporal retrieval metrics | [TempoEval](examples/TEMPOEVAL.md), [Ragas paired knowledge gate](examples/RAGAS.md) (development) |
| Agent frameworks | [LangChain](examples/LANGCHAIN.md), [Promptfoo](examples/PROMPTFOO.md), [Haystack BM25 + rendered prompt](examples/HAYSTACK.md) (development) |
| Vector search | [Qdrant local mode and serialized context](examples/QDRANT.md), [multi-chunk version grouping](examples/QDRANT.md#multi-chunk-documents-group-before-limiting-development), [LlamaIndex](examples/LLAMAINDEX.md) |
| SQL or search | [SQLite](examples/SQLITE.md), [FTS5 cutoff starvation](examples/FTS.md), [cache cutoff contamination](examples/CACHE.md) |
| Versioned data | [CSV import](examples/CSV_IMPORT.md), [activation and rollback](examples/activation/README.md), [manifest audit](examples/AUDIT.md), [Git publication history](examples/git_history/README.md) |
| AI memory and changing preferences | [Late updates and obsolete same-fact context](examples/agent_memory/README.md) |
| Tool payloads | [Preserve evidence while shrinking JSON with ToolSlice](examples/cross_project/README.md) |
| Structured model output | [Response schema](examples/RESPONSE_SCHEMA.md), [local model audit](examples/LOCAL_MODEL.md) |

## Interactive playground

[Open the live playground](https://akashsinghpanwar.github.io/asof-guard/) in your browser; no install or sign-in required.

[Download the standalone HTML playground](https://github.com/Akashsinghpanwar/asof-guard/blob/main/docs/index.html)
using GitHub's download/raw-file control, then open it locally. GitHub's code
viewer does not execute the page. It shows captured results for both fixtures,
plus a context switch that keeps scripted answers fixed and exposes both missing
citations and uncited future evidence. The latter deliberately plants future
IDs: ordinary membership passes 168/168, while the strict knowledge gate
passes 30/168. Selections update a stable URL fragment with the public fixture
and case ID, so the same local or hosted page can restore the exact scenario.
No model calls or measured model failure rate.

## Try v0.3.0 in 30 seconds

This older section is retained for v0.3.0 reproduction.

Install the [published alpha wheel](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.3.0) in a fresh Python 3.10+ environment. No Git checkout,
API credentials, model calls or extra runtime packages needed. The URL pins
the verified artifact by SHA-256.

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.3.0/asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee'
asof-guard demo
asof-guard demo --context
```

The first demo catches wrong-version citations (15/36 → 36/36 full passes).
The second holds the scripted answer fixed while changing the model-facing
evidence (36/36 → 20/36 or 11/36 context-aware passes).

## Install

Start with the [v0.5.0 wheel](#try-v050-in-30-seconds). The older [v0.3.0 GitHub pre-release](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.3.0)
contains the SDK, CLI and both self-contained demos, with a wheel, source
package and SHA-256 checksums. Use the checksum-pinned wheel above, or see
[the full guide](GUIDE.md#install) for a reproducible source checkout.
There is no PyPI release. Older v0.2.0 examples remain pinned for reproduction.

## Where it fits

Use AsOf Guard for structured facts in versioned policies, product manuals,
analytics snapshots and other historical knowledge bases. It checks scalar
facts and exact citation IDs. It does not infer semantic entailment, verify
the authenticity of source documents, reconstruct missing history, or
guarantee a production agent's correctness. The reference manifest must be
independently trusted.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Report a use case or issue](https://github.com/Akashsinghpanwar/asof-guard/issues/new/choose)

AI-assisted development; no employer or unpublished research data is included.
