# Detect citations that were never supplied to the model

An answer can cite the exact eligible source ID and still misrepresent
how it was produced. The ID may have been memorized, guessed or copied
from earlier state, while the actual prompt contained another edition.
Version-aware evaluation should check both historical eligibility and
exact membership in the independently captured input context.

This is particularly relevant when newer amendments and old clauses
compete during retrieval; for example, a [public LightRAG feature request](https://github.com/HKUDS/LightRAG/issues/3037)
describes obsolete and amended clauses being ranked together. AsOf Guard
does not implement LightRAG amendment precedence or solve legal questions.
This example only adds a deterministic test for emitted version IDs.

## Try the installed context demo

Use a fresh Python 3.10+ environment and the published v0.3.0 wheel:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.3.0/asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee'
asof-guard demo --context
asof-guard demo --context --format json
```

Once installed, run the command from any directory without a corpus file,
SDK, network call or LLM. It computes the 36 synthetic cases from the
bundled fixture and keeps the scripted correct responses fixed in three
independently simulated context conditions: eligible IDs (36/36), latest
IDs (20/36), and eligible cards with IDs removed (11/36, legitimate
abstentions). All ordinary grades pass in each condition. The printed
counterexample includes the actual query, response, visible source IDs
and issue code. Exit 0 means the controlled contrast was demonstrated,
not that the intentionally failing scenarios passed or your own system
was tested. JSON includes the corpus digest and both coverage results.
For real SDK retrieval and serialization, see [Qdrant](QDRANT.md#check-what-actually-reached-the-model).

## Capture two independent files

Keep the existing observations JSON (query and actual emitted response).
Separately, at the application boundary after retrieval, filtering,
reranking and any payload compression, record IDs for the actual versioned
sources made available to the candidate. For a single context per query,
deduplicate repeated occurrences of one version ID:

```json
{
  "corpus_sha256": "<trusted corpus digest>",
  "contexts": [
    {"case_id": "<trusted query ID>", "source_ids": ["refund-v1"]}
  ]
}
```

The capture must belong to the **same execution** as observations.
Never reconstruct context from the model's claimed citations or the
evaluator's expected sources. For multistep agents, define and audit
what evidence the answering model actually receives; this adapter is
not a trace authenticator and cannot infer message-specific visibility.

```sh
asof-guard context-suite corpus.json observations.json contexts.json > context-report.json
```

Python: `grade_context_suite(corpus, observations, contexts)`. It always
requires complete coverage in both files. Use the original `--plan` and
`--limit` if running an explicit query scope. Duplicate IDs, malformed
records and stale corpus hashes are invalid. Missing context (even for
abstentions), extra context rows, missing observations or newly invalid
citations fail the global gate.

The report preserves the ordinary value/evidence result as
`base_passed` and adds `citations_in_context`, missing context IDs and
`CITATION_NOT_IN_CONTEXT` diagnostics. A source ID may be present in context
but still be the wrong vintage, so ordinary evidence validation remains
mandatory. An empty citation list has vacuous membership when the context
was captured; normal response grading still rejects answers with no
citations. This does not establish semantic entailment, content integrity,
source authenticity, causal use of retrieved material or data authorization.
Keep reports and capture files private if they contain sensitive facts.

## Capture paired files in one run (development)

Rather than manually joining independent logs, call the application once
per query and return an independently captured context list plus its
structured answer. The helper attaches the trusted query case ID and
corpus digest to both outputs, so completion order cannot mispair them.

```python
from asof_guard import capture_context_suite, grade_context_suite

# Application-specific callback (use your own retrieval/model functions).
def respond(query):
    cards = retrieve_authorized_evidence(query)
    visible = build_actual_model_input(query, cards)
    # Extract IDs from the evidence actually supplied, after all filtering,
    # projection and serialization. Never extract from the model response.
    ids = list(dict.fromkeys(extract_visible_source_ids(visible)))
    response = call_model_and_parse_response(visible)
    return {"response": response, "context_source_ids": ids}

observations, contexts = capture_context_suite(corpus, respond)
report = grade_context_suite(corpus, observations, contexts)
if not report["all_passed"]:
    raise SystemExit("Context evidence regression failed")
```

For an async application use `await capture_context_suite_async(corpus,
respond_async, max_concurrency=4)`. Both helpers preflight the entire
query plan or boundary scope, preserve trusted case order, snapshot
returned lists, and stop without returning partial files on malformed
context or response. The async helper cancels and awaits outstanding
workers after failure; cancellation cannot undo calls already sent.
No hidden retries, costs, timeouts or data access are introduced by the
helper; the caller owns those decisions. The files still need to be kept
together and captured authentically. An empty context is permitted and is
not treated as a missing context record. Duplicate IDs must be deduplicated
at the input boundary; if duplicate or malformed IDs are returned, capture
fails rather than silently repairing them. The `query_plan` and `limit`
arguments must match when grading. The offline counterfactual below now
uses this paired capture helper, not a manual join.

## Capture from OpenTelemetry (development)

[Local SDK span replay](OTEL_CONTEXT.md) demonstrates a run-scoped context
trace with complete coverage and checks for dropped or altered attributes.

## Gate a CI build with JUnit

```sh
asof-guard context-suite corpus.json observations.json contexts.json --format junit > context-report.xml
```

The CLI exits 0 only if both files cover the exact query scope and every
observed answer passes the ordinary evidence check plus context membership.
Exit 1 denotes a failing gate; exit 2 denotes invalid input. The XML counts
response checks and separate missing/unexpected coverage checks, so failure
totals may exceed the number of failed responses. Properties record the
ordinary pass count, combined pass count and both coverage summaries. Raw
source IDs, answer values and queries are omitted; unexpected capture IDs are
hashed. Treat reports as sensitive even so.

The released v0.3.0 reusable GitHub Action supports the `contexts` input:

```yaml
- uses: ./  # when the AsOf Guard source is checked out at the action location
  with:
    corpus: corpus.json
    observations: observations.json
    contexts: contexts.json
    report: context-report.xml
```

In a consuming repository, replace `./` with the audited commit reference
for the AsOf Guard action. The `query-plan` and `limit` inputs work as
before. Context mode is an absolute gate; it cannot be combined with
`baseline` (incremental value/evidence-only comparison). Providing both
is an error, never a fallback to a weaker gate. Artifact upload can use
`if: always()` to retain reports from failing but well-formed runs.
The action does not overwrite a previous report.

## Counterfactual replay

```sh
python -m examples.context_replay
python -m examples.context_replay --corpus examples/pep719/corpus.json
```

The scripted correct answers are deliberately held fixed while the
independent toy retrieval context is switched between date-aware and
latest-version retrieval. IDs are recorded from serialized evidence cards,
not copied from the scripted answer. This simulates a candidate emitting an eligible
citation despite not seeing it. It is a controlled counterfactual, not
observed LLM behavior.

| Fixture | Ordinary full passes (both modes) | Latest context membership + ordinary gate | Eligible context + ordinary gate |
| --- | ---: | ---: | ---: |
| Synthetic | 36/36 | 20/36 | 36/36 |
| Archived PEP 719 | 132/132 | 84/132 | 132/132 |

64 of 168 fixed responses fail the additional check in the deliberately
inconsistent context condition. No model calls or claims of real-world
failure rates. The regression exercises both directions: valid membership
alone cannot rescue wrong-date answers, and a correct eligible answer
cannot rescue a missing citation in the captured context.

## Read a redacted Markdown report (development)

The next development version supports `--format markdown` for context
reports, in addition to the released v0.3.0 JSON and JUnit outputs. From
a reviewed development checkout installed with `python -m pip install .`:

```sh
asof-guard context-suite corpus.json observations.json contexts.json --format markdown > context-report.md
```

Exit status remains the **absolute** context gate: 0 for pass, 1 for failure,
2 for invalid inputs. A report with all 36 ordinary answers correct but only
20 combined passes is explicitly a failure. Even 36 combined passes cannot
make a report green if the independent context capture contains an extra
or missing case. The table reports exact coverage separately for observations
and contexts; a custom query plan includes its digest. Use
`context_markdown_summary(report)` for a result from `grade_context_suite`.

The report contains aggregate metrics, fixed issue codes, and digests only;
it does not echo query dates, fact names, source identifiers, answers, or
arbitrary unexpected case IDs. Aggregates and digests may still be sensitive.
Review before exposing them in a PR or GitHub job summary. If using a GitHub
Actions CLI step, append the report to `$GITHUB_STEP_SUMMARY` only after
successful report generation (exit 0 or 1), and preserve the original exit
status:

```sh
rc=0
asof-guard context-suite corpus.json observations.json contexts.json --format markdown > context-report.md || rc=$?
if [ "$rc" -le 1 ]; then cat context-report.md >> "$GITHUB_STEP_SUMMARY"; fi
exit "$rc"
```

### Both formats from one composite-action run (development)

A reviewed development checkout also supports the optional
`markdown-report` input. It renders the exact same graded result as
the JUnit output, so no second grading pass or model call is needed:

```yaml
- uses: ./  # use an immutable reviewed commit in a different repository
  with:
    corpus: corpus.json
    observations: observations.json
    contexts: contexts.json
    report: context-report.xml
    markdown-report: context-report.md
```

Both paths must be distinct, new files inside the checked-out workspace,
with existing parent directories (no automatic overwrite). Both are
rendered for well-formed pass or fail results. Invalid inputs or report
paths fail the action; retain reports from failing runs only after review.
A filesystem error while writing outputs can leave a file, and still fails
the action. The option also works with the ordinary absolute evidence gate,
and [incremental `baseline` mode](INCREMENTAL_CI.md). It is off by default, and is not
part of the released v0.3.0 action.

## Compare releases without masking new context failures (development)

An existing pipeline may have known failures, making an immediate absolute
gate impractical. The current development SDK/CLI adds a paired incremental
context gate. It compares each query's value, eligible evidence, and
membership in the actual model-facing context separately. All four captures
must cover the same trusted query scope exactly once.

```sh
asof-guard compare-context corpus.json baseline-observations.json baseline-contexts.json candidate-observations.json candidate-contexts.json --format markdown
```

Use `--format junit` for CI dashboards or `--format json` (default) for
detailed per-case diagnostics. Exit 0 means no **new** failing value, evidence,
or context membership checks; existing failures may remain. Exit 1 means
new regression or incomplete/unexpected coverage in any capture (no paired
transitions calculated on incomplete coverage). Exit 2 means invalid input.
A case can fail even when combined and ordinary aggregate scores stay equal.

Capture both runs independently; never derive context from emitted citations
or regenerate the approved baseline from the candidate. Use the same
evaluator-owned `--plan` and `--limit` on both runs if applicable. Markdown
omits raw identifiers and queries; JUnit uses case hashes, and coverage
IDs are hashed too. Hashes and aggregate counts may still be sensitive.
JSON includes query details and issue codes; review before sharing.

### Reproduce with fixed answers

From a reviewed development checkout:

```python
import json
from pathlib import Path
from asof_guard import Corpus, capture_context_suite, compare_context_suites
from examples.retrieval_demo import retrieve

rows = json.loads(Path("examples/corpus.json").read_text())
corpus = Corpus.from_json(rows)

def capture(corrected):
    return capture_context_suite(corpus, lambda q: {
        "response": retrieve(rows, q, point_in_time=True),
        "context_source_ids": retrieve(rows, q, point_in_time=corrected)["source_ids"],
    })

old, old_context = capture(True)
new, new_context = capture(False)
report = compare_context_suites(corpus, old, old_context, new, new_context)
assert report["baseline"]["summary"]["base_passed"] == report["candidate"]["summary"]["base_passed"] == 36
assert report["transitions"]["context"]["regressed"] == 16
assert not report["no_regressions"]
```

This is a scripted counterfactual, not model quality. Both ordinary suites
pass 36/36, but 16 context memberships regress without changing any answers.
Swapping which query loses an ID also fails even at identical scores.
This is exact ID membership, not proof of causal use or authenticity.
The `compare-context` command, SDK and paired composite action are
new development features, not in v0.3.0. To use the paired gate in CI,
point to a reviewed development checkout or immutable commit:

```yaml
- uses: ./  # local reviewed source; pin a reviewed commit across repositories
  with:
    corpus: corpus.json
    baseline: baseline-observations.json
    baseline-contexts: baseline-contexts.json
    observations: candidate-observations.json
    contexts: candidate-contexts.json
    report: paired-context.xml
    markdown-report: paired-context.md
```

The three optional inputs `baseline`, `baseline-contexts` and `contexts`
must all be supplied for paired comparison. `contexts` alone keeps the
absolute context gate, and `baseline` alone keeps the ordinary incremental
gate. Any partial paired configuration is rejected without writing reports;
incomplete coverage in a valid configuration writes failing reports. All
input and new output paths must be inside the checked-out workspace.

## Reject uncited future evidence (development)

Citation membership does not tell you whether a prompt also contains future
evidence that the model did not cite. In development checkouts, use:

```sh
asof-guard context-suite corpus.json observations.json contexts.json \
  --require-known-context --format markdown
```

Or call `grade_context_suite(corpus, observations, contexts,
require_known_context=True)`. This opt-in check assumes **every recorded
evidence ID** maps to the trusted manifest, including evidence about other
facts. It refuses unknown IDs (`UNKNOWN_CONTEXT_SOURCE`) and IDs whose
`known_from` is strictly after the query's knowledge cutoff
(`FUTURE_CONTEXT_KNOWLEDGE`). Missing capture still fails. Raw JSON lists
offending IDs for local debugging; Markdown and JUnit omit them.

It is specifically a knowledge-availability gate, not a universal
effective-date or relevance check: a previously known superseded revision or
a future-effective policy already announced by the cutoff may be useful
background. The emitted citation still has to pass the full two-clock
eligibility check. If context includes external evidence not represented by
the manifest, catalog it independently before enabling this option. This
cannot detect leakage from uncaptured IDs, model training or arbitrary text.

Try a one-command demonstration from an installed **development** wheel
(or a source installation, not the published v0.3.0):

```sh
asof-guard demo --knowledge
asof-guard demo --knowledge --format json
```

It holds the scripted responses fixed and reports 36/36 membership passes
in both conditions, versus 36/36 clean and 6/36 contaminated strict passes.
The installed command needs no Git checkout, fixture files or model.
It exits 0 only when the controlled contrast is actually demonstrated.

Reproduce the full two-fixture counterfactual from the repository root:

```sh
python -m examples.context_knowledge_demo
python -m examples.context_knowledge_demo --corpus examples/pep719/corpus.json
```

| Fixture | Ordinary + membership | Strict knowledge gate | Uncited future evidence cases |
| --- | ---: | ---: | ---: |
| Synthetic | 36/36 | 6/36 | 30 |
| PEP 719 archive | 132/132 | 24/132 | 108 |

The artificial retriever appends all future same-fact records to otherwise
correct context before serialization. Membership is captured from those cards,
not the response. Both scripted answers and their citations stay fixed;
the counts are a deliberate leakage stress test, not a measured LLM failure
rate. The CLI option is currently development-only. The development paired gate
and composite action also accept this option; both retain their original
membership semantics by default.

To gate newly failing knowledge checks, run both captures under the same
policy:

```sh
asof-guard compare-context corpus.json old-answers.json old-contexts.json \
  new-answers.json new-contexts.json --require-known-context --format markdown
```

The knowledge-availability dimension is compared independently of citation
membership and full passes. Even equal aggregate scores cannot hide a new
failing case. Pre-existing failures are visible but do not by themselves
block the incremental gate; use the absolute gate to require zero failures.
A case that already fails the knowledge dimension is not graded for worsening
number of offending IDs.

For the development composite action use `require-known-context: 'true'`
in addition to `contexts`. For incremental mode also provide `baseline`
and `baseline-contexts`. Invalid boolean strings and a missing context input
refuse the configuration rather than downgrade to ordinary evidence checks.
The redacted JUnit and Markdown reports mark the strict knowledge policy.

## Prevent accidental cross-run file pairing (development)

When an application runs the same regression matrix twice, its answers and
contexts might have the same corpus digest and case IDs, yet come from
different executions. Use a new opaque run ID at capture time:

```python
from uuid import uuid4
from asof_guard import capture_context_suite, grade_context_suite

# app_callback records actual model input IDs and the emitted response
# in one application execution, as in the earlier examples.
observations, contexts = capture_context_suite(
    corpus, app_callback, capture_id=uuid4().hex,
)
report = grade_context_suite(corpus, observations, contexts,
                             require_capture_id=True)
```

The optional `capture_id` is stored in both JSON files. It must be a unique
32-character lowercase hexadecimal identifier, not an email, API key or
other sensitive string. The bounded async capture accepts the same option.
For independently exported captures, the application must assign the same
fresh run ID at capture time to both files. The standalone synchronous
`capture_suite(..., capture_id=run_id)` and bounded async
`capture_suite_async(..., capture_id=run_id)` support this with a separate
actual context export, as in the [OpenTelemetry example](OTEL_CONTEXT.md).
Do not add it retrospectively to make unrelated captures match.

If either file contains an ID, the other must contain the same ID. With
`require_capture_id=True`, untagged legacy pairs also refuse grading. CLI
equivalents:

```sh
asof-guard context-suite corpus.json observations.json contexts.json --require-capture-id
asof-guard compare-context corpus.json old-obs.json old-ctx.json new-obs.json new-ctx.json --require-capture-id
```

For the development composite action, set `require-capture-id: 'true'`
alongside context inputs. Pair comparison validates both pairs separately;
tagged baseline and candidate must have **distinct** acquisition IDs. Reusing
the same tagged acquisition for both comparisons is rejected, even if both
pairs are individually valid. Redacted reports record
matching status, not the actual ID. Invalid or mismatched IDs fail before
grading and produce no reports. Existing untagged captures remain compatible
unless the requirement is enabled. The IDs prevent accidental file mixups,
not deliberate tampering or proof that a model saw the recorded data.

## Reject known but ineligible same-fact context (development)

A retriever can return an old, already-known policy revision alongside the
correct one. The answer and citation can both be correct; the ordinary
membership and strict knowledge-cutoff gates intentionally allow historical
background. If your **application explicitly promises only eligible
revisions of the requested fact**, opt in to the stronger gate:

```sh
asof-guard context-suite corpus.json observations.json contexts.json \
  --require-eligible-fact-context --format markdown
asof-guard compare-context corpus.json baseline.json baseline-context.json \
  candidate.json candidate-context.json --require-eligible-fact-context --format junit
asof-guard repeat-context corpus.json run1.json run1-context.json \
  run2.json run2-context.json --trials 2 --require-eligible-fact-context --format markdown
```

Use the same `--plan` on both captures if applicable. Python:
`grade_context_suite(..., require_eligible_fact_context=True)`,
`compare_context_suites(..., require_eligible_fact_context=True)`, or
`grade_repeated_context_suites(..., require_eligible_fact_context=True)`.
The development composite action supports
`require-eligible-fact-context: 'true'` with the same context capture inputs.
It requires contexts and also enables the global known-context gate; this
option is **not** in the released v0.5.0 wheel or action.

The global gate rejects unknown or future IDs anywhere. The additional
fact-eligibility dimension rejects visible, catalogued IDs of the queried
fact that are outside its effective or knowledge interval. Known evidence
for other facts can remain as background. It does not prohibit multiple
eligible but conflicting records: ordinary reference resolution still
decides whether to abstain. A failing same-fact dimension reports
`INELIGIBLE_FACT_CONTEXT`; comparison detects newly failing
`fact_eligibility` transitions and repeat reports intermittent failures.
Raw JSON contains the ineligible IDs, whereas Markdown and JUnit omit
them. This is a strict ID-based capture policy, not proof of causal use,
textual entailment, or a general stale-memory ban.

[Reproduce the eight-case synthetic memory contrast](agent_memory/README.md#known-but-obsolete-memories-development).
