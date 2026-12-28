# Gate your own high-value application queries

Generated boundary matrices test each version transition, but an application
may also have specific historical queries that must never regress. An explicit
query plan lets you enforce exact coverage of those queries without running
the whole Cartesian matrix. It does not replace exhaustive boundary testing.

Create a trusted query-only plan from a JSON list of query objects
(fact key, effective date, knowledge date). The plan binds each normalized
query to a stable case ID and the trusted corpus digest. It can include
queries for absent fact identifiers to test abstention.

```sh
python -m asof_guard plan examples/corpus.json examples/custom_queries.json > plan.json
```

The three supplied queries include two requests for the same effective date
with different knowledge cutoffs and one for an absent policy. Send this
query-only file to your application; never let the application select or
alter the evaluator's query plan. This offline runner mirrors the
[external JSONL example](QUERY_ONLY.md):

```sh
python - <<'PY'
import json
from pathlib import Path
from examples.retrieval_demo import retrieve
plan = json.loads(Path("plan.json").read_text())
rows = json.loads(Path("examples/corpus.json").read_text())
with Path("responses.jsonl").open("w") as out:
    for case in reversed(plan["cases"]):
        response = retrieve(rows, case["query"], point_in_time=True)
        out.write(json.dumps({"corpus_sha256": plan["corpus_sha256"],
                              "case_id": case["case_id"], "response": response}) + "\n")
PY
python -m asof_guard assemble examples/corpus.json responses.jsonl --plan plan.json > observed.json
python -m asof_guard suite examples/corpus.json observed.json --plan plan.json --format markdown
# 3/3 full passes, exact coverage, exit 0
python -m asof_guard compare examples/corpus.json observed.json observed.json --plan plan.json
```

Use the same independently retained plan for capture, assembly, grading and
comparison. Providing `--plan` always enforces complete coverage of the
plan (reports mark the scope and plan digest), even when `--require-complete` is not spelled out. Missing and
unexpected results fail the gate, duplicate observations are invalid, and
an empty response file fails coverage. Without a plan, existing generated
boundary behavior is unchanged. `--limit` limits explicit plan size when
provided; the input must be nonempty and unique.

In Python:

```python
from asof_guard import make_query_plan, capture_suite, grade_suite

plan = make_query_plan(corpus, queries)
observations = capture_suite(corpus, app_callback, query_plan=plan)
report = grade_suite(corpus, observations, query_plan=plan)
```

## Use it in GitHub Actions

The latest development composite action accepts a `query-plan` input in
addition to the corpus and observation files. Use a reviewed commit
containing this input (the published v0.2.0 action does not support it).
For a checkout of this repository, the following local action invocation
generates an explicit-plan JUnit report and fails CI on any missing case:

```yaml
- uses: ./
  with:
    corpus: examples/corpus.json
    observations: observed.json
    query-plan: plan.json
    report: plan-report.xml
```

For an external workflow, replace `./` with a verified immutable
`Akashsinghpanwar/asof-guard@3a7c03b1149ccd355cf99abf5d63e68b93bb64a3` reference. Keep the plan and
corpus under evaluator control; use a new report path and generate
observations in an earlier read-only step. Without the optional input,
the original boundary gate remains unchanged.

The plan contains no expected decisions or citations; grade the observations
against the trusted corpus. A corpus digest and case IDs detect mismatches,
not an untrusted runner deliberately fabricating outputs. This validates
the chosen plan only, not every historical query.
