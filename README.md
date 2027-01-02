# AsOf Guard

**Your AI got the answer right. It cited the wrong document.**

Imagine a support chatbot is asked what the refund policy was on February 10.
It says **30 days**, but cites the March 15 revision. The number is right;
the historical evidence is wrong.

AsOf Guard catches this before you ship a chatbot or AI agent that reads
changing documents. It tests exact source versions at the requested date,
not just the answer. Free, offline, MIT licensed. No API key or LLM judge.

[**Try the interactive demo →**](https://akashsinghpanwar.github.io/asof-guard/)
· [Hugging Face mirror](https://huggingface.co/spaces/akash018/asof-guard-playground)
· [AI memory example](https://akashsinghpanwar.github.io/asof-guard/memory.html)
· [Real government notices](https://akashsinghpanwar.github.io/asof-guard/register.html)
· [Check your own numeric policy](https://akashsinghpanwar.github.io/asof-guard/check.html)

## Try v0.6.1 in 30 seconds

Python 3.10+ in a fresh environment. Install the [released early alpha](https://github.com/Akashsinghpanwar/asof-guard/releases/tag/v0.6.1) and run:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.1/asof_guard-0.6.1-py3-none-any.whl#sha256=78aaf6d6434b72d59986fee1dd15eae0ffb67e2d18589d77cfd15cf87762d5db'
asof-guard demo
asof-guard demo --knowledge
```

The first demo runs the offline refund-policy test. The second catches
uncited future documents that slipped into the model's input even when its
answer was correct. No Git checkout, model call, or external database.

## Copy it into your project

- **I have a chatbot:** [SQLite policy example](examples/eligible_starter/README.md) with a real local database and a CI config.
- **I already test RAG:** [DeepEval custom metric](examples/deepeval_recipe/README.md) or [pytest recipe](examples/PYTEST.md).
- **I want a CI gate:** [copyable v0.6.0 workflow](examples/eligible_starter/README.md#copy-into-github-actions-v060).
- **I use a coding agent:** [install the portable skill](#use-as-an-ai-agent-skill).

## Why two dates?

The **effective date** says when a fact applies. The **knowledge cutoff**
says which revision was available at that time. Retroactive corrections
can have different dates, so filtering by just one is not enough.

![Archived Python 3.13 schedule replay: the same May 8 value, October 9 citation fails a September 15 cutoff; date-aware September 7 citation passes.](docs/evidence-flow.png)

| Offline replay | Baseline full passes | Date-aware full passes |
| --- | ---: | ---: |
| Synthetic refund policy | 15/36 | 36/36 |
| Archived Python 3.13 schedule ([PEP 719](examples/pep719/README.md)) | 72/132 | 132/132 |

In the second replay, 24 questions had the right value but the wrong edition
under latest-only retrieval. In a separate [48-case Federal Register replay](examples/federal_register/README.md),
14 cases had the right value but wrong edition. These are controlled scripted
retrieval experiments, **not measured LLM accuracy or production failure rates**.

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

The third column is evidence correctness: the same answer fails if its source was not yet known.

## Use it with your RAG pipeline

1. Create an independently trusted manifest of facts, source IDs, and version intervals.
2. Generate historical boundary queries without giving answers to the candidate.
3. Capture actual answers and cited IDs; run the gate before deployment.

```sh
asof-guard cases corpus.json --queries-only > queries.json
# Run your app on each query and save its responses.
asof-guard assemble corpus.json responses.jsonl > observations.json
asof-guard suite corpus.json observations.json --require-complete --format markdown
```

[Batch format and offline runner](examples/QUERY_ONLY.md) · [Python capture API](GUIDE.md#plug-your-existing-pipeline-into-the-boundary-suite) · [Check what actually reached the model](examples/CONTEXT.md) · [Compare runs without hiding regressions](examples/INCREMENTAL_CI.md) · [Full developer guide](GUIDE.md)

## Integrations and examples

| If you use… | Start here |
| --- | --- |
| GitHub Actions / CI | [Copyable v0.6.0 starter](examples/eligible_starter/README.md#copy-into-github-actions-v060), [v0.4.0 strict starter](examples/strict_starter/README.md), [direct composite action](GUIDE.md#add-a-ci-gate-with-the-github-composite-action) |
| Evaluation and tests | [DeepEval](examples/deepeval_recipe/README.md), [pytest](examples/PYTEST.md), [paired regression gate](GUIDE.md#compare-candidate-and-baseline-without-hiding-regressions) |
| Temporal retrieval metrics | [TempoEval](examples/TEMPOEVAL.md), [Ragas paired knowledge gate](examples/RAGAS.md) (development) |
| Agent frameworks | [LangChain](examples/LANGCHAIN.md), [Promptfoo](examples/PROMPTFOO.md), [Haystack BM25 + rendered prompt](examples/HAYSTACK.md) (development) |
| Vector search | [Qdrant local mode and serialized context](examples/QDRANT.md), [multi-chunk version grouping](examples/QDRANT.md#multi-chunk-documents-group-before-limiting-development), [LlamaIndex](examples/LLAMAINDEX.md), [RAGFlow retrieval-response replay (offline)](examples/RAGFLOW.md), [LanceDB table snapshots](examples/lancedb_snapshots/README.md) |
| SQL or search | [SQLite](examples/SQLITE.md), [FTS5 cutoff starvation](examples/FTS.md), [cache cutoff contamination](examples/CACHE.md) |
| Versioned data | [CSV import](examples/CSV_IMPORT.md), [activation and rollback](examples/activation/README.md), [manifest audit](examples/AUDIT.md), [Git publication history](examples/git_history/README.md) |
| AI memory and changing preferences | [Late updates and obsolete same-fact context](examples/agent_memory/README.md), [Mem0 rank-stage replay](examples/mem0_ranking/README.md) |
| Tool payloads | [Preserve evidence while shrinking JSON with ToolSlice](examples/cross_project/README.md) |
| Structured model output | [Response schema](examples/RESPONSE_SCHEMA.md), [local model audit](examples/LOCAL_MODEL.md) |

## Use as an AI agent skill

Install the reviewed skill into your current project (Node.js 22.20+, using
the third-party [skills CLI](https://github.com/vercel-labs/skills)):

```sh
npx --yes skills@1.13.1 add https://github.com/Akashsinghpanwar/asof-guard/tree/aabd5e4475fd0459109cb3012a451ac0764ed98c/skills/asof-guard --skill asof-guard --agent codex claude-code --project --copy --yes --no-telemetry --no-config
```

This installs pinned, reviewable instructions in the current project only.
See the [skill's instructions](skills/asof-guard/SKILL.md) and [historical installation notes](https://github.com/Akashsinghpanwar/asof-guard/blob/9f92ca3ba4f1f69c6c8e8d25dd047f1f58c6efa6/README.md#use-as-an-ai-agent-skill). The pinned skill installs the reviewed v0.6.0 package. Restart your agent, then ask it to check your chatbot's historical citations, starting with the offline demo. The skill does not make model calls by itself.

## Interactive playground

[Open the live playground](https://akashsinghpanwar.github.io/asof-guard/) or
[download the standalone HTML](https://github.com/Akashsinghpanwar/asof-guard/blob/main/docs/index.html)
and open it locally. No account, analytics, or model calls.
[Colab notebook](https://colab.research.google.com/github/Akashsinghpanwar/asof-guard/blob/main/examples/quickstart.ipynb) ·
[Public dataset](https://huggingface.co/datasets/akash018/asof-guard-pep719) ·
[Verified dataset download](examples/pep719/dataset/README.md#download-the-pinned-hugging-face-files) ·
[Animated walkthrough](https://dev.to/akashsinghpanwar/your-rag-got-the-date-right-why-did-the-citation-still-fail-4577)

## Install

For new users, use the [v0.6.1 GitHub quickstart](#try-v061-in-30-seconds). No PyPI release yet.
For pinned historical examples, use their named version. Older install
instructions remain accessible below; the [full guide](GUIDE.md#install)
explains source installs and compatibility.

### Try v0.6.0 in 30 seconds

For historical examples pinned to v0.6.0, use the [verified wheel](https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.0/asof_guard-0.6.0-py3-none-any.whl#sha256=c0ef359ac1ab4f0c249f5ab124a456d7f89a252e45f02b247db49963113ec3cb) with the same install command and demos. New users should choose v0.6.1 above.

### Try v0.5.0 in 30 seconds

[Historical v0.5.0 wheel](https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.5.0/asof_guard-0.5.0-py3-none-any.whl#sha256=a1f80af54c971c3a29c0f5610c992973d752d7679d8aa4d8abfbf189e7b5b4f6) · [released repeated-context replay](examples/repeated/README.md#no-git-replay-with-the-published-v050-package).

### Try v0.3.0 in 30 seconds

[Historical v0.3.0 wheel](https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.3.0/asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee) · [context demo](examples/CONTEXT.md#try-the-installed-context-demo).
Use the same install command with that pinned wheel URL, followed by
`asof-guard demo` and `asof-guard demo --context`.

[Detailed historical examples and recipes](https://github.com/Akashsinghpanwar/asof-guard/blob/9f92ca3ba4f1f69c6c8e8d25dd047f1f58c6efa6/README.md).

## Where it fits

AsOf Guard checks scalar facts and exact evidence IDs against a trusted
manifest. It cannot infer semantic entailment, authenticate documents,
reconstruct missing history, or guarantee a production agent's correctness.
The v0.6.0 stronger obsolete-context policy is optional; see the
[SQLite example](examples/eligible_starter/README.md).

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) ·
[Share a real use case or report a bug](https://github.com/Akashsinghpanwar/asof-guard/issues/new/choose)

AI-assisted development; no employer or unpublished research data is included.
