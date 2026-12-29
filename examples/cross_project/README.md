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

## Try both released packages in 30 seconds

No Git checkout, API key, or LLM required. Use a fresh Python 3.10+ environment:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.2.0/asof_guard-0.2.0-py3-none-any.whl#sha256=40de5eeca4d75259dc82566073f79ce4ca24417eee63ae572cb1802873a41e86' 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.2.0/toolslice-0.2.0-py3-none-any.whl#sha256=cd49d6e3b4e68e54b77bddd71dcc251d72127deb3065bc3eabb13f3b07cdc3ae'
```

Paste this example into a Python file. The tool has already retrieved a
historical refund policy; its output includes an unnecessary diagnostic trace.
Both projections retain the same answer, but only one keeps the evidence.

<!-- joint-quickstart:start -->
```python
from asof_guard import Corpus, Query, grade
from toolslice import compile_policy

corpus = Corpus.from_json([
    dict(source_id="old", fact="refund_days", value=30,
         effective_from="2026-01-01", known_from="2025-12-01",
         known_to="2026-03-15"),
    dict(source_id="corrected", fact="refund_days", value=30,
         effective_from="2026-01-01", known_from="2026-03-15"),
])
query = Query.from_dict(dict(fact="refund_days",
                            effective_on="2026-02-10", known_on="2026-02-10"))
raw = dict(status="answer", value=30, source_ids=["old"],
           retrieval_trace={"inspected_versions": ["old", "corrected"]})
fields = {"status": {"type": "string"}, "value": {"type": "integer"}}
for keep in (False, True):
    contract = dict(fields)
    if keep:
        contract["source_ids"] = {"type": "array", "items": {"type": "string"}}
    policy = compile_policy({"type": "object", "fields": contract})
    visible = policy.project(raw, max_bytes=100).value
    # Capture only what the answer stage received. Never infer a missing ID.
    response = dict(visible, source_ids=visible.get("source_ids", []))
    result = grade(corpus, query, response)
    print(keep, result["value_ok"], result["evidence_ok"])
```
<!-- joint-quickstart:end -->

```text
False True False
True True True
```

The first column is whether the projection keeps source IDs. Both values pass;
only the second response also passes evidence validation. A strict payload
budget is not a substitute for an explicit evidence contract.

## Reproduce all 168 cases

After installing the same wheels above, copy the replay script and the
two fixture files into an external scratch directory:

```sh
# From a clone of main:
scratch=$(mktemp -d)
cp examples/cross_project/replay.py "$scratch/cross-replay.py"
cp examples/corpus.json "$scratch/synthetic-corpus.json"
cp examples/pep719/corpus.json "$scratch/archive-corpus.json"
cd "$scratch"
python cross-replay.py synthetic-corpus.json --value-type integer
python cross-replay.py archive-corpus.json --value-type string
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

## Also test actual evidence context with v0.3.0

[Try both released v0.3.0 packages without Git](CONTEXT_PROJECTION.md#try-both-v030-releases-without-git): all 168 ordinary responses
pass, but dropping IDs from evidence cards fails 79 membership checks.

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
