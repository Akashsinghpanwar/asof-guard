# Haystack: catch stale revisions and missing evidence in the rendered prompt

This offline example uses the real Haystack 3.6.0 `InMemoryBM25Retriever`,
`Pipeline`, `Document` and `PromptBuilder`. It shows why filtering by both
clocks **before limiting retrieval** matters, and why checking only the
answer's value and citation doesn't establish that the cited revision was
in the actual prompt.

## Run

From a reviewed development checkout, create a virtual environment and run:

```sh
python -m pip install 'haystack-ai==3.6.0' .
export HAYSTACK_TELEMETRY_ENABLED=False
python -m examples.haystack_demo --mode as-of > corrected.json
python -m examples.haystack_demo --mode effective-only > baseline.json
# Expected exit 1 for baseline: version regression detected.
python -m examples.haystack_demo --mode stale-context > stale.json
# Expected exit 1: ordinary checks pass; context membership fails.
python -m examples.haystack_demo --corpus examples/pep719/corpus.json --mode as-of > archive.json
```

The demo uses no credentials, embedding model, generator or provider
requests. It opts out of Haystack telemetry before importing the framework.
The tests block network connections during actual candidate replay. The
reference facts are the existing synthetic refund policy and the frozen
[public PEP 719 archive](pep719/README.md); no private data is used.

## Results (complete fixture coverage)

| Corpus | Retrieval / context mode | Ordinary value + evidence passes | With rendered-prompt membership |
| --- | --- | ---: | ---: |
| Synthetic (36 queries) | Effective only, latest known revision | 15/36 | 15/36 |
| Synthetic | Both clocks | 36/36 | 36/36 |
| Synthetic | Fixed correct response, stale prompt | 36/36 | 20/36 |
| PEP archive (132 queries) | Effective only, latest known revision | 72/132 | 72/132 |
| PEP archive | Both clocks | 132/132 | 132/132 |
| PEP archive | Fixed correct response, stale prompt | 132/132 | 84/132 |

The last mode is a **scripted counterfactual**, not an LLM empirical result:
it holds the response from the corrected retrieval fixed while changing
only the model-facing prompt. Across the two fixtures, ordinary checks
pass all 168 but 64 citation memberships fail. The replay is not a claim
about semantic retrieval quality, LLM accuracy, or failure rates in actual
applications.

## How it works

1. Populate an actual in-memory Haystack document store with one immutable
   `Document.id` per fact version and independently trusted version metadata.
2. Pass integer date ordinals to the Haystack query-time metadata filters:
   `effective_from <= effective_on < effective_to` and
   `known_from <= known_on < known_to`. Missing end dates use a sentinel
   larger than the maximum supported date. The exact fact key limits the
   scope before ranking. The flawed baseline intentionally omits the
   knowledge filter and chooses the most recent knowledge revision among
   retrieved effective hits. This is a controlled ordering on small fixtures,
   not a BM25 benchmark.
3. In corrected mode retrieve up to two version rows; abstain on zero or
   more than one rather than hiding overlap with top-1. This example assumes
   one document per version; for chunked indexes, group versions before
   limiting (see [Qdrant grouping](QDRANT.md#multi-chunk-documents-group-before-limiting-development)).
4. Render the selected cards to JSON using **actual** `PromptBuilder.run()`;
   parse those bytes to obtain context IDs. The scripted response is based
   on returned documents, not the expected evaluator answer. In a real app,
   capture at the final generator input boundary, after any other filtering,
   rendering or truncation, not by reconstructing from emitted citations.

```python
from examples.haystack_demo import capture
from asof_guard import Corpus, grade_context_suite
import json
from pathlib import Path

rows = json.loads(Path("examples/corpus.json").read_text())
observations, contexts = capture(rows, mode="as-of")
report = grade_context_suite(Corpus.from_json(rows), observations, contexts)
assert report["all_passed"]
```

## Gate a Haystack release

Use `--capture` to export an observation/context pair and save each member
as a separate JSON file. Independently collect approved baseline and
candidate runs. Use [`compare-context`](CONTEXT.md#compare-releases-without-masking-new-context-failures-development)
with all four files for paired CI, or the absolute `context-suite` gate in
v0.3.0. The examples and new paired CI integration are development features;
no new package release is required for this offline checkout tutorial.

The reference manifest must be independently trusted. These ID membership
checks do not prove causal use, content authenticity, or semantic entailment.

Haystack reference: [BM25 retriever](https://docs.haystack.deepset.ai/docs/3.5/inmemorybm25retriever),
[metadata filters](https://docs.haystack.deepset.ai/docs/3.3/metadata-filtering),
[telemetry opt-out](https://docs.haystack.deepset.ai/docs/telemetry).
