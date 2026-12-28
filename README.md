# AsOf Guard

**Your RAG answered 30 days. It was right. Its evidence was wrong.**

An offline Python toolkit to catch stale, future, or superseded citations in AI
answers. Check the document version that was eligible at the requested date,
not just whether the answer matches today's value.

```text
Question:     What refund window applied on Feb 10, as known that day?
AI answer:    30 days, refund-v1-closed (not known until Mar 15)
Value:        PASS
Evidence:     FAIL — FUTURE_KNOWLEDGE
```

No LLM judge, API key, telemetry, or vector database required. MIT licensed;
early alpha with a dependency-free runtime.

## Try it in 30 seconds

Install the tested development revision in a fresh Python 3.10+ environment
with Git, then run its bundled offline demo:

```sh
python -m pip install 'git+https://github.com/Akashsinghpanwar/asof-guard.git@eaa7c2183da0f7a1fd39bf9b70d46ca6c1f6cde6'
asof-guard demo
```

```text
Effective-date only: 30 days, refund-v1-closed
  Value: PASS | Evidence: FAIL
Both dates: 30 days, refund-v1
  Value: PASS | Evidence: PASS
Full boundary replay: 15/36 -> 36/36
```

This is actual scripted retrieval on a synthetic fixture, not a model accuracy
benchmark. Use `asof-guard demo --format json` for machine-readable diagnostics.

[Download v0.2.0](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.2.0) · [Open in Colab](https://colab.research.google.com/github/Akashsinghpanwar/asof-guard/blob/main/examples/quickstart.ipynb) · [Notebook source](examples/quickstart.ipynb) · [Full developer guide](GUIDE.md) · [Animated explanation](https://dev.to/akashsinghpanwar/your-rag-got-the-date-right-why-did-the-citation-still-fail-4577) · [Public benchmark dataset](https://huggingface.co/datasets/akash018/asof-guard-pep719)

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

## Use it with your RAG pipeline

1. Export an independently trusted version manifest: fact key, scalar value,
   unique source ID, effective and knowledge intervals.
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
format and a working offline runner. For Python, use
[`capture_suite` or `capture_suite_async`](GUIDE.md#plug-your-existing-pipeline-into-the-boundary-suite)
with a read-only application callback. No gold labels are passed to it.
Use a [custom query plan](examples/QUERY_PLAN.md) for exact coverage of
application-specific regression queries. [Explain individual citation failures](examples/EXPLAIN.md) with their exact version intervals. [Plan changed-manifest regressions](examples/delta/README.md), including removed facts. [Audit reference history](examples/HISTORY.md) before testing an updated index. [Gate repeated application trials](examples/repeated/README.md) to catch intermittent citation failures.

## Integrations and examples

| If you use… | Start here |
| --- | --- |
| GitHub Actions / CI | [Copyable v0.2.0 starter kit](examples/starter/README.md), [JUnit, Markdown and composite action](GUIDE.md#publish-regression-reports-in-ci) |
| Existing tests | [pytest](examples/PYTEST.md), [paired regression gate](GUIDE.md#compare-candidate-and-baseline-without-hiding-regressions) |
| Agent frameworks | [LangChain](examples/LANGCHAIN.md), [Promptfoo](examples/PROMPTFOO.md) |
| Vector search | [Qdrant local mode](examples/QDRANT.md) |
| SQL or search | [SQLite](examples/SQLITE.md), [FTS5 cutoff starvation](examples/FTS.md), [cache cutoff contamination](examples/CACHE.md) |
| Versioned data | [CSV import](examples/CSV_IMPORT.md), [activation and rollback](examples/activation/README.md), [manifest audit (latest main)](examples/AUDIT.md) |
| Tool payloads | [Preserve evidence while shrinking JSON with ToolSlice](examples/cross_project/README.md) |
| Structured model output | [Response schema](examples/RESPONSE_SCHEMA.md), [local model audit](examples/LOCAL_MODEL.md) |

## Interactive playground

[Download the standalone HTML playground](https://github.com/Akashsinghpanwar/asof-guard/blob/cf15b8573810cdf81645a13871c2bf9fe7dd53c7/docs/index.html)
using GitHub's download/raw-file control, then open it locally. GitHub's code
viewer does not execute the page. It shows captured results for both fixtures
without network access or model calls.

## Install

The verified [v0.2.0 GitHub pre-release](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.2.0)
contains the SDK, CLI, archive benchmark, query-only exports, external JSONL
assembly and several integrations. It includes a wheel, source package and SHA-256
checksums. Install the fixed tag with Python 3.10+ and Git:

```sh
python -m pip install 'git+https://github.com/Akashsinghpanwar/asof-guard.git@v0.2.0'
asof-guard --help
```

The 30-second installed demo, Qdrant example, cache replay and custom query
plans landed on main **after** the reviewed v0.2.0 snapshot. The demo
above pins an older CI-green development commit; current main identifies
itself as `0.3.0.dev0`, not a published release. There is no PyPI release.
See [the full guide](GUIDE.md#install) for a reproducible development checkout.

## Where it fits

Use AsOf Guard for structured facts in versioned policies, product manuals,
analytics snapshots and other historical knowledge bases. It checks scalar
facts and exact citation IDs. It does not infer semantic entailment, verify
the authenticity of source documents, reconstruct missing history, or
guarantee a production agent's correctness. The reference manifest must be
independently trusted.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Report a use case or issue](https://github.com/Akashsinghpanwar/asof-guard/issues/new/choose)

AI-assisted development; no employer or unpublished research data is included.
