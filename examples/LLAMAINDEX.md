# Test exact evidence versions in LlamaIndex retrieval (development)

A similarity search can retrieve today's document revision even when the
question asks about a previous date. If an updated document repeats the old
number, answer-only tests can miss that error.

This example uses the **actual LlamaIndex core 0.14.26** in-memory
`VectorStoreIndex`, `MetadataFilters`, `QueryBundle` and returned
`NodeWithScore` objects. Each node ID identifies a particular fact version.
The vectors are explicit, synthetic two-dimensional vectors made to rank
recent editions higher, not learned embeddings. No model is called.

Run from a development checkout with Python 3.12:

```sh
python -m pip install llama-index-core==0.14.26 .
python -m examples.llamaindex_demo --mode effective-only > baseline.json
python -m examples.llamaindex_demo --mode as-of > corrected.json
asof-guard suite examples/corpus.json baseline.json --require-complete --format markdown
asof-guard suite examples/corpus.json corrected.json --require-complete --format markdown
```

The baseline gate deliberately exits 1, so run the commands separately
if your shell stops on nonzero exit codes. Repeat with
`--corpus examples/pep719/corpus.json` on both capture commands and use
the same corpus in both grading commands.

| Scripted replay | Effective-only full passes | Both date intervals |
| --- | ---: | ---: |
| Synthetic policy | 15/36 | 36/36 |
| Archived PEP 719 | 72/132 | 132/132 |

The archive baseline returns 96 correct values, but only 72 fully
correct responses. The fixed version uses the actual retrieved node's
ID and metadata, not the evaluator's reference decision.

## Apply this pattern to your RAG

1. Index explicit fact version IDs and verified effective and availability
   intervals; this example stores dates as integer day ordinals, including
   an explicit open-end sentinel.
2. Filter by fact and both half-open intervals before ranking
   (`from <= cutoff < to`). In the example, retrieving two eligible versions
   within one exact fact means ambiguity and produces an abstention.
3. Capture the **actual emitted** answer and citation IDs. If you add an LLM
   answer-generation stage, grade its emitted citations rather than replacing
   them with the IDs of retrieved nodes.
4. Require full boundary coverage and distinguish value from evidence success.

The [LlamaIndex metadata filter reference](https://developers.llamaindex.ai/python/framework-api-reference/storage/vector_store/)
and [official Simple Vector Store example](https://developers.llamaindex.ai/python/framework/integrations/vector_stores/simpleindexdemo/)
describe these APIs. This test only establishes behavior for the pinned
in-memory implementation and fixed fixtures; backend filter support,
approximate indexing, real embeddings and model synthesis may differ.
Audit actual output and authorization separately.

```sh
python -m unittest discover -s tests -p test_llamaindex_demo.py -v
```

The tests execute all 168 cases in both modes, fail the expected wrong
baseline, verify exact cutoff transitions and ambiguous retrieval, and
block socket connections during replay. LlamaIndex is an optional example
dependency; AsOf Guard's core remains dependency-free.
