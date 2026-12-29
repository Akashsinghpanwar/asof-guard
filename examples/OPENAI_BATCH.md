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

## Offline regression

```sh
python -m unittest discover -s tests -p test_openai_batch.py -v
```

Tests generate synthetic provider-shaped envelopes around the independent
scripted retrieval captures. Shuffled import preserves all 36 synthetic and
132 archived PEP 719 observations. The archived corrected replay remains
132/132, while the latest-only result remains 72/132. Tests also exercise
missing, duplicate, failed, malformed, stale-corpus and wrong-run results.
These are local interface tests, not live provider requests or model-quality
measurements. No credentials are needed.
