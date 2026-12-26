# Regression-test document activation and rollback

Version-aware knowledge bases need more than a check that the number returned
by an AI agent is right. When a document is updated, indexing fails, or the
original version is reactivated, the answer must retain the evidence actually
used for the requested historical cutoff.

This synthetic example is relevant to public requests such as
[RAGFlow's document version management feature request](https://github.com/infiniflow/ragflow/issues/17815).
It is a standalone acceptance-test illustration, not a RAGFlow integration,
implementation of that request, or endorsement by its maintainers.

| Date | Event | Active evidence ID | Return days |
|---|---|---|---:|
| Jan 10, 2026 | First activation | manual-v1@a1 | 30 |
| Feb 10 | Updated version activated | manual-v2@a2 | 30 |
| Mar 1 | New version fails indexing | manual-v2@a2 | 30 |
| Mar 10 | Original version reactivated | manual-v1@a3 | 30 |

The failed candidate contains 60 days and should never become active. Although
the first and last immutable revision are the same, their activation events
are distinct. A historical audit can require both the document revision and
activation episode. The example uses composite source IDs because AsOf Guard
requires a unique ID per fact-version interval. Only use that convention if
your application emits or captures the actual revision and activation event.
Do not infer an episode from the question or grade a bare revision ID as if
it were a recorded activation. If only immutable revision identity matters
to your use case, this stronger episode-level contract is not appropriate.

From a current development checkout:

```sh
python -m examples.activation.replay --mode current > current.json
python -m asof_guard suite examples/activation/corpus.json current.json --require-complete
# Exit 1: 11/12 correct values, but 7/12 correct evidence/full passes.
python -m examples.activation.replay --mode as-of > historical.json
python -m asof_guard suite examples/activation/corpus.json historical.json --require-complete
# Exit 0: 12/12 full passes.
python -m asof_guard compare examples/activation/corpus.json current.json historical.json
# Exit 0: no newly failing dimensions.
```

The baseline always uses the current activation. The corrected retrieval reads
the last successful activation at or before the requested knowledge date.
Both use the same fixed effective scope starting January 1. Four of the
baseline cases have correct values but wrong evidence. The generated boundary
matrix does not include every possible intermediate event, so the included
tests explicitly check the failed-index date and rollback boundaries.

## Adapt this to a real application

1. Create test revisions in a disposable test environment only.
2. Record successful activations independently from the retrieval result,
   including failures, and freeze the trusted expected intervals.
3. Capture the real query output, including the source identity actually
   selected; test before activation, at activation, after failure, and after
   rollback.
4. Assert both value and evidence, and require complete coverage in CI.

This toy replay does not exercise indexing, transactional activation, access
control, or an actual AI model. Test those behaviors on your own system. It
models changes on distinct calendar days; intraday activation needs a finer
timestamp contract than AsOf Guard's current day-level schema.
