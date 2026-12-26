# Test historical SQL-backed AI retrieval without an LLM

If your RAG tool retrieves structured facts from SQL, filtering only by the
effective date can select a correction that had not been published at the
requested cutoff. This local SQLite example executes actual parameterized SQL
queries and captures the results through the same evidence regression API.
No database server, model, network or extra Python dependency is required.

Use a current development checkout (this example was added after v0.1.0).
From its root:

```sh
python -m examples.sqlite_demo --mode effective-only > baseline.json
python -m asof_guard suite examples/corpus.json baseline.json --require-complete
# Exit 1: 15/36 full passes, although 27/36 values were correct.
python -m examples.sqlite_demo --mode as-of > fixed.json
python -m asof_guard suite examples/corpus.json fixed.json --require-complete
# Exit 0: 36/36 full passes.
```

Run the same SQL on the frozen [PEP 719 archive](pep719/README.md):

```sh
python -m examples.sqlite_demo --corpus examples/pep719/corpus.json --mode effective-only > archive-baseline.json
python -m examples.sqlite_demo --corpus examples/pep719/corpus.json --mode as-of > archive-fixed.json
python -m asof_guard suite examples/pep719/corpus.json archive-baseline.json --require-complete
# Exit 1: 72/132 full passes; 24 correct values with wrong evidence.
python -m asof_guard suite examples/pep719/corpus.json archive-fixed.json --require-complete
# Exit 0: 132/132 full passes.
python -m asof_guard compare examples/pep719/corpus.json archive-baseline.json archive-fixed.json
# Exit 0: no newly failing value/evidence checks.
```

Both modes use the identical trusted snapshot. The baseline selects the most
recently known version matching the effective date. The corrected query adds
these conditions (all dates are normalized ISO calendar days):

```sql
AND known_from <= :known_on
AND (known_to IS NULL OR :known_on < known_to)
```

The effective interval is also half-open. The corrected lookup retrieves at
most two rows: zero or two means abstain, exactly one means answer with the
stored source ID. JSON-encoded scalar storage preserves distinctions such as
`true`, `1`, and `1.0`. Values and dates are bound as parameters, not
interpolated into SQL. See [the implementation](sqlite_demo.py).

For an actual AI application, replace the example callback with your real
query/retrieval/generation path and return the citations that path actually
emitted. Use an independently maintained trusted reference manifest; do not
grade an application against a manifest guessed from its answers. This example
loads the same frozen fixture into SQLite to demonstrate SQL filter behavior,
not independently validate the upstream factual data. It is neither a model
accuracy nor performance benchmark, nor a complete production storage design.
