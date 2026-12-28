# Test the changed evidence manifest, including removed facts

When a versioned RAG knowledge base changes, rerunning the entire boundary
matrix may be expensive. A targeted plan can test the facts whose trusted
records were added, removed or modified, while still including date
boundaries that disappeared from the new snapshot.

From the latest development checkout:

```sh
python -m asof_guard delta-plan examples/delta/before.json examples/delta/after.json
python -m asof_guard delta-plan examples/delta/before.json examples/delta/after.json --plan-only > plan.json

python -m examples.delta.replay --stale-index > stale.json
python -m asof_guard suite examples/delta/after.json stale.json --plan plan.json --format markdown
# Exit 1: 10/12 full passes.

python -m examples.delta.replay > current.json
python -m asof_guard suite examples/delta/after.json current.json --plan plan.json --format markdown
# Exit 0: 12/12 full passes.

python -m asof_guard compare examples/delta/after.json stale.json current.json --plan plan.json
```

The synthetic change includes a retroactive correction with the same value,
one old record retired from the trusted manifest, and an unchanged fact.
The stale index incorrectly answers for the removed record and uses a
superseded citation for the corrected value. The corrected index passes
all 12 targeted queries, including the removed fact's expected abstention.
The removal is intentional in this fixture; real manifests should preserve
historical records when those records remain legitimate evidence.

For each changed fact, the planner crosses effective and knowledge dates
from the **union of both snapshots' boundaries and preceding days**. That
includes mixed old/new date pairs and a fact entirely absent from the new
snapshot. The plan is bound to the new corpus digest and contains only
queries, not expected values or citation decisions. The report lists changed
source IDs and facts for the evaluator's own review; use `--plan-only` for
candidate inputs. An unchanged canonical corpus returns zero queries and
a null plan; this is not a passing application evaluation. If the generated
plan exceeds the explicit limit, the command exits 2 with no partial plan.

Python API: `plan_changes(previous_corpus, current_corpus, limit=10000)`.
Use its `query_plan` with capture, assembly, suite and comparison; always
grade both application versions against the same new trusted manifest.

This checks **changed reference records**, not all affected behaviour of
the application. Changes to prompts, retrieval configuration, model,
authorization, cross-fact retrieval or an index bug can also affect
unchanged facts; retain a full boundary run and independent high-value
queries where those risks matter. No model accuracy or latency claim.
