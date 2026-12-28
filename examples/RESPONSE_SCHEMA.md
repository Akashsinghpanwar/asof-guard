# Prevent contradictory answer and abstention structures

A model may return syntactically valid JSON while abstaining with a value.
In the archived [local model smoke test](LOCAL_MODEL.md), this occurred in
eight of twelve attempts. Use the optional generation schema to distinguish
answers from abstentions before grading:

```sh
python -m asof_guard response-schema > response.schema.json
```

Or in Python:

```python
from asof_guard import response_schema
schema = response_schema()
```

The schema uses Draft 2020-12 `oneOf`. Answers require a JSON scalar (string,
number or boolean) and at least one distinct nonempty source ID. Abstentions
require explicit null and an empty source list. No expected values or
query-specific source IDs are embedded in the schema.

Configure a generator or validator that supports this schema. Not every
structured-output provider supports all these keywords, including root unions,
regular expressions or uniqueness. Do not assume that passing it to an API
enforces it. The offline grader remains the authority for source identity,
temporal eligibility, exact value and evidence matching; it retains existing
diagnostics for malformed or missing citations.

## Replay the archived actual model responses

Install the optional development validator, then run:

```sh
python -m pip install jsonschema
python -m unittest discover -s tests -p test_response_schema.py -v
```

The original broad schema accepts all 12 recorded completions. The new
schema accepts one and rejects eleven: eight abstentions with a value and
three other abstentions with citations. These
are **offline validation results**, not a new model run or evidence that a
constrained decoder will improve model accuracy. A response with the
right JSON shape and future citation still passes schema validation but
fails the AsOf Guard evidence check.

A subsequent [actual paired decoder smoke test](LOCAL_MODEL.md#paired-decoder-audit-28-dec-2026)
used a narrower integer/one-citation variant. Structural compliance
improved, but all strict responses abstained. A valid structure is still
not evidence of a correct answer.
