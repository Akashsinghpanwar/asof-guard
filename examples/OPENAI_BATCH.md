# Gate a Responses API Batch run on exact citations (development)

If your evaluation already uses the OpenAI Responses API Batch workflow,
reuse downloaded result files instead of writing a custom ID join.
This adapter is entirely offline: it does not select a model, generate prompts,
upload files, call the service or incur provider charges.

Start with your evaluator's trusted corpus and optionally a trusted query plan:

```sh
asof-guard openai-batch-plan corpus.json --run-id retrieval-build-42 > batch-plan.json
```

Each entry has `query`, `case_id` and a stable 64-hex-character `custom_id`
derived from the corpus digest, supplied run label and query ID. Give your
application runner only the query and custom ID; no reference answers are
computed. Use a distinct run label for each candidate model, retrieval
configuration and trial. Save the original plan and configuration.

When constructing your own authorized batch request file, use each entry's
`custom_id` unchanged; set `method` to POST and `url` to /v1/responses.
Your application's request body supplies its model, prompt and retrieved
evidence. Have it return one JSON object with status, value and source_ids.
See the [official Batch guide](https://developers.openai.com/api/docs/guides/batch)
for request and result format; always review evidence privacy before upload.
This adapter targets final, single-message text responses, not unfinished tool
calls or multi-message agent loops.

After your own batch completes, download its output file and check its error
file. Retain both original files. Do not discard failed requests to improve
scores. Import using the original run label:

```sh
set -e
asof-guard openai-batch-import corpus.json downloaded-output.jsonl --run-id retrieval-build-42 > observations.json
asof-guard suite corpus.json observations.json --require-complete --format markdown
```

Use the same `--plan original-plan.json` and `--limit` throughout, if supplied.
The import refuses unknown or duplicate IDs, HTTP errors, failed/incomplete
responses, refusals, tool calls, multiple messages/content parts, duplicate
JSON keys and malformed answers. It does not reinterpret a provider refusal as
an evidence abstention. Missing output remains missing and the complete suite
fails. If you choose to rerun failed requests, record them separately and keep
the original trial; the adapter never retries or repairs responses.

A matching ID only detects accidental mixing; it cannot prove which provider,
model, retrieval configuration or evidence produced the output.

## Bind the downloaded output to model-facing context (0.4 development)

For context-aware CI, generate a new opaque capture ID **before** constructing
the batch request file. Save it with the original query scope and run label:

```sh
CAPTURE_ID=$(python -c 'import uuid; print(uuid.uuid4().hex)')
asof-guard openai-batch-plan corpus.json --run-id retrieval-build-42 \
  --capture-id "$CAPTURE_ID" > batch-plan.json
```

The resulting custom IDs are different from unbound IDs: they incorporate this
capture ID and the entire trusted query scope. Use them unchanged in the
provider requests. For each request, independently log the source IDs from the
actual serialized input **after** retrieval, filtering and budget truncation.
Write one JSONL row to `context-rows.jsonl` with exactly
`corpus_sha256`, `capture_id`, `case_id` and `source_ids` (an array).
Use the digest and case ID from the plan; the source IDs must come from the
request renderer, never from the returned answer or the evaluator's gold.
Log an empty array when the input genuinely contained no evidence, not when
context logging failed. Save the capture ID with the logs.

After downloading completed output, restore the original capture ID:

```sh
set -e
asof-guard openai-batch-import corpus.json downloaded-output.jsonl \
  --run-id retrieval-build-42 --capture-id "$CAPTURE_ID" > observations.json
asof-guard assemble-context corpus.json context-rows.jsonl \
  --capture-id "$CAPTURE_ID" > contexts.json
asof-guard context-suite corpus.json observations.json contexts.json \
  --require-capture-id --require-known-context --format markdown
```

Reuse the same `--plan` and `--limit` for all four commands, when applicable.
A different capture ID or smaller overlapping query scope cannot import the
original output in bound mode; legacy/unbound results cannot be retrospectively
tagged. Unknown, duplicate and malformed records abort without partial output.
Missing response or context rows fail complete grading. Enable
`--require-known-context` only when all captured evidence IDs belong to the
trusted corpus: it also detects uncited future evidence. These identifiers
prevent accidental mixing, not forgery or proof of provider-side input.
The adapter does not inspect unlogged text or authenticate context.

## Try the complete local workflow without credentials

The development fixture uses the actual plan/import and context-assembly
entry points with synthetic provider-shaped output. It saves the exact
serialized evidence input separately from the scripted answer. It does
**not** construct an uploadable request file or call a model.

From the development checkout in a fresh directory for each run:

```sh
python -m examples.openai_batch_context_demo batch-clean
python -m examples.openai_batch_context_demo batch-leak --contaminated
```

Each directory includes its corpus, query-only batch plan, capture ID,
rendered input records, independently recorded context rows and shuffled
provider-shaped output. Import both runs without regenerating identifiers:

```sh
set -e
for run in batch-clean batch-leak; do
  capture=$(cat "$run/capture-id.txt")
  python -m asof_guard openai-batch-import "$run/corpus.json" \
    "$run/provider-output.jsonl" --run-id offline-replay \
    --capture-id "$capture" > "$run/observations.json"
  python -m asof_guard assemble-context "$run/corpus.json" \
    "$run/context-rows.jsonl" --capture-id "$capture" > "$run/contexts.json"
done
python -m asof_guard context-suite batch-clean/corpus.json \
  batch-clean/observations.json batch-clean/contexts.json \
  --require-capture-id --require-known-context --format markdown
# Exit 0: 36/36
```

Try the contaminated run separately (these commands intentionally fail):

```sh
python -m asof_guard context-suite batch-leak/corpus.json \
  batch-leak/observations.json batch-leak/contexts.json \
  --require-capture-id --require-known-context --format markdown
# Exit 1: 6/36 strict, despite 36/36 ordinary and citation membership checks
python -m asof_guard context-suite batch-clean/corpus.json \
  batch-clean/observations.json batch-leak/contexts.json \
  --require-capture-id --require-known-context
# Exit 2: incompatible capture IDs, no report
```

Use `--fixture pep719` with two new output directories for the archived
fixture: 132/132 clean and 24/132 strict in the deliberately contaminated
condition. The fixture refuses an existing run directory rather than
overwriting any captures. Replace the simulated renderer and download
steps with your own authorized application's actual independently logged
inputs and provider output. Do not use the fixture's scripted retrieval
answers as your own model results.

## Offline regression

```sh
python -m unittest discover -s tests -p test_openai_batch.py -v
```

Tests generate synthetic provider-shaped envelopes around the independent
scripted retrieval captures. Shuffled import preserves all 36 synthetic and
132 archived PEP 719 observations. The archived corrected replay remains
132/132, while the latest-only result remains 72/132. Tests also exercise
missing, duplicate, failed, malformed, stale-corpus and wrong-run results.
Bound tests independently serialize input context and provider-shaped output for
all 168 frozen cases, reject cross-run and cross-scope joins, and detect
uncited future-context leakage while scripted answers remain unchanged.
These are local interface tests, not live provider requests or model-quality
measurements. No credentials are needed.

## Chat Completions Batch (development)

Applications using the OpenAI Batch endpoint `/v1/chat/completions`
rather than Responses can now use the same independent evidence tests.
Select the endpoint **before acquisition** on both plan and import:

```sh
asof-guard openai-batch-plan corpus.json --run-id chat-build-1 --endpoint chat-completions > batch-plan.json
# Construct your authorized requests with those exact custom IDs and
# url /v1/chat/completions; request one choice and a final structured text answer.
# After downloading your own output:
asof-guard openai-batch-import corpus.json output.jsonl --run-id chat-build-1 --endpoint chat-completions > observations.json
asof-guard suite corpus.json observations.json --require-complete --format markdown
```

The importer accepts one choice, index 0, finished with `stop`, containing
assistant JSON text. Tool calls, multi-choice output, streaming chunks,
truncation, content refusals, malformed JSON and HTTP errors refuse the
whole import; a failed request is not an evidence abstention. Chat
Completions import diagnostics omit raw row details. IDs are
endpoint-scoped, so an identical run label and capture ID cannot
accidentally join a Responses plan to a Chat Completions output. The
default Responses plan retains its existing IDs and behavior.

### Replay without a model or API key

From a development checkout:

```sh
capture=$(python -m examples.openai_batch_context_demo chat-clean --fixture refund --endpoint chat-completions)
asof-guard openai-batch-import chat-clean/corpus.json chat-clean/provider-output.jsonl --run-id offline-replay --capture-id "$capture" --endpoint chat-completions > chat-clean/observations.json
asof-guard assemble-context chat-clean/corpus.json chat-clean/context-rows.jsonl --capture-id "$capture" > chat-clean/contexts.json
asof-guard context-suite chat-clean/corpus.json chat-clean/observations.json chat-clean/contexts.json --require-capture-id --require-known-context
```

Create another new directory with `--contaminated` and its own capture ID to
test the same scripted answers against context containing uncited future
evidence. Test results for both frozen fixtures:

| Fixture / mode | Ordinary answers | Membership | Strict context |
| --- | ---: | ---: | ---: |
| Synthetic refund / clean | 36/36 | 36/36 | 36/36 |
| Synthetic refund / leaked | 36/36 | 36/36 | 6/36 |
| PEP 719 archive / clean | 132/132 | 132/132 | 132/132 |
| PEP 719 archive / leaked | 132/132 | 132/132 | 24/132 |

These are local scripted, provider-shaped records, not real model results.
The fixture writes independently serialized context and the response file;
it never uploads requests. Use the original endpoint, capture ID and
query scope in real applications; the identifiers detect accidental joins,
not deliberate tampering.
