# Catch historical citation regressions in a LangChain Runnable

A return value can be correct while the selected document version is wrong.
This runnable example uses actual LangChain Documents and an async Runnable
sequence, with no LLM, vector store, or API calls. It tests a synthetic policy
fixture, not model quality.

From the repository root, in a fresh Python 3.12 virtual environment:

```sh
python -m pip install 'langchain-core==1.9.6' .
python -m examples.langchain_demo --mode effective-only > baseline.json
asof-guard suite examples/corpus.json baseline.json --require-complete
# Exit 1: 15/36 full passes (27 correct values; 15 correct evidence).
python -m examples.langchain_demo --mode as-of > fixed.json
asof-guard suite examples/corpus.json fixed.json --require-complete
# Exit 0: 36/36 full passes.
```

The two stages in [langchain_demo.py](langchain_demo.py) choose a local Document
using effective and, optionally, knowledge time, then return its actual value
and source ID. The capture adapter receives only the query, never the expected
response. It saves observations in stable order even with concurrent calls.
The example disables optional LangSmith tracing.

For your own read-only test chain:

```python
from asof_guard import capture_suite_async, grade_suite

async def evaluate(corpus, chain):
    observations = await capture_suite_async(
        corpus, chain.ainvoke, max_concurrency=4
    )
    return grade_suite(corpus, observations, require_complete=True)
```

The final stage must return a dictionary in the
[response contract](../README.md), including the citations genuinely emitted
by your application, not citations inferred after it responds. For other
output formats, add a strict mapping stage. Do not turn missing citations into
guessed ones. Disable tracing if test data is sensitive and enforce your own
timeouts, rate limits and model budgets before connecting a live service.
The core package does not depend on LangChain. This example uses
[RunnableLambda](https://reference.langchain.com/python/langchain-core/runnables/base/RunnableLambda)
and [ainvoke](https://reference.langchain.com/python/langchain-core/runnables/base/RunnableLambda/ainvoke).
