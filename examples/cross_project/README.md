# Reduce RAG tool payloads without losing evidence

The two open-source tools address different parts of a production RAG
boundary. [ToolSlice](https://github.com/Akashsinghpanwar/toolslice) projects
an explicitly trusted JSON field contract; AsOf Guard checks whether the
application's emitted source ID was eligible at the requested dates.

A too-aggressive projection can still retain the correct numeric or
string answer while dropping the field needed to verify its provenance.
This example uses both **actual published v0.2.0 packages** and replays
the synthetic policy and archived PEP 719 fixtures. A deterministic,
independent retriever emits the eligible source ID, answer value, and an
illustrative verbose retrieval trace containing inspected version metadata.
The scripted answer stage reads only its visible payload, never gold labels
or hidden evidence. There are no model calls.

![Measured offline replay: citation-preserving projection is 94.2% smaller and passes all 168 cases; value-only projection misses evidence on 79 cases.](results.svg)

## Reproduce

Copy this example script and the two fixture files into an external
scratch directory, or run from a clone of main. From a fresh environment:

```sh
python -m pip install 'git+https://github.com/Akashsinghpanwar/asof-guard.git@v0.2.0' 'git+https://github.com/Akashsinghpanwar/toolslice.git@v0.2.0'
# From the repo root (for exact released imports, run the copied script outside the checkout):
python examples/cross_project/replay.py examples/corpus.json --value-type integer
python examples/cross_project/replay.py examples/pep719/corpus.json --value-type string
```

The script reports summed compact UTF-8 **payload bytes** over every query,
and independently grades the captured responses. These are not HTTP transfer
sizes, token billing, latency or LLM accuracy measurements.

| Fixture / projection | Summed compact bytes | Correct values | Full passes |
| --- | ---: | ---: | ---: |
| Synthetic raw with trace | 32,188 | 36/36 | 36/36 |
| Synthetic preserve source IDs | 2,020 | 36/36 | 36/36 |
| Synthetic value only | 1,113 | 36/36 | 11/36 |
| PEP 719 raw with trace | 178,030 | 132/132 | 132/132 |
| PEP 719 preserve source IDs | 10,082 | 132/132 | 132/132 |
| PEP 719 value only | 4,694 | 132/132 | 78/132 |

The value-only policy intentionally removes the source ID field. It retains
every answer value yet fails all 25 answerable synthetic queries and all
54 answerable archive queries. Corrected projections preserve **every actual
emitted citation ID**. They remove only the illustrative trace, not evidence.
Different payload distributions or consumer needs will change these numbers.

## Applying the pattern

- Authorize upstream data and define a trusted, task-specific projection
  contract. Keep the exact source IDs (and any other information required
  by the consuming application). ToolSlice will enforce required fields,
  types and hard output budgets; an intentionally omitted field is not
  automatically recognized as semantically essential.
- Capture the actual response of your agent/tool pipeline and grade it
  against an independently maintained AsOf Guard corpus. Do not derive
  source IDs from the evaluator's expected decisions.
- Treat projection failures as explicit errors; never fall back to sending
  the raw response or supplying a guessed citation.

This demonstration uses two original/public-domain reference fixtures and
a synthetic diagnostic payload; it does not measure model behavior, prove
source authenticity, or replace authorization, retrieval quality and
end-to-end semantic tests.
