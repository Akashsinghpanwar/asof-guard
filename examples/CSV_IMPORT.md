# Start from an existing CSV version manifest

If you already maintain a trusted spreadsheet or SQL export of versioned
facts, convert it into an AsOf Guard evidence snapshot without writing an
adapter. This command is available in development builds after v0.1.0.

Export UTF-8 CSV with these seven column names (column order is flexible):

```csv
source_id,fact,value_json,effective_from,effective_to,known_from,known_to
refund-v1,refund_days,30,2026-01-01,,2025-12-01,2026-03-15
```

- `value_json` is a JSON scalar literal: `30`, `30.0`, `true`, or a JSON
  string. The JSON string `"30"`, when CSV-escaped, occupies the cell
  `"""30"""`. Use a CSV writer for correct quoting; do not confuse numbers,
  booleans and text.
- Dates use exact YYYY-MM-DD calendar days. Empty `effective_to` and
  `known_to` cells mean open ends; all other fields must be supplied.
- No guessing dates, generating source IDs, deduplication, or silently
  fixing invalid intervals. Keep the original source/version provenance.

From a current development checkout:

```sh
python -m asof_guard import-csv examples/corpus.csv > imported.json
python -m asof_guard cases imported.json > cases.json
python -m examples.retrieval_demo --mode as-of > observations.json
python -m asof_guard suite imported.json observations.json --require-complete
# Exit 0: all 36 cases pass; the normalized digest matches examples/corpus.json.
```

The included [CSV](corpus.csv) encodes the same synthetic source records as
[the original JSON](corpus.json). The example retriever uses the original
JSON, so a successful complete suite also confirms both inputs have the same
normalized corpus digest. For real usage, capture your own application's
actual structured responses rather than expected answers. The importer
validates format, not the truth or publication history of the records.

Invalid input exits 2 with no JSON output. Redirect to a **new** output
file rather than an existing snapshot: the shell can truncate redirection
targets before the CLI validates input. An empty value cell is invalid;
only a deliberately encoded JSON empty string is a valid empty string.
