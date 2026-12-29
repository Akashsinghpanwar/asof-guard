# Shrink evidence cards without losing the citation identifier

Even a perfect answer and historically valid citation cannot establish that
the cited document was supplied in the evidence context. A projection policy
can retain document values but omit the ID needed to associate those values
with a particular version. The ordinary evidence gate would still pass if
the answer cites the expected version independently.

This example uses the **published v0.3.0 packages** for ToolSlice's payload API
and AsOf Guard's context-membership regression gate. It deliberately
holds every independently scripted response fixed while changing only
the evidence cards delivered in the serialized tool payload. This is a
controlled counterfactual, not an observed LLM result.

## Try both v0.3.0 releases without Git

Install in a fresh Python 3.10+ environment (no API key, model, or source
checkout). Both wheel URLs are checksum-pinned:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.3.0/asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee' 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.3.0/toolslice-0.3.0-py3-none-any.whl#sha256=870f465f47e907097a715fd54aae01c19b27c6e8f98d7b42f6735eda48821339'
```

This single-query example represents a parallel policy lookup and status
tool call. ToolSlice checks the original call IDs, then AsOf Guard verifies
the answer and the IDs actually visible in the projected bytes.
One response is scripted and held fixed to isolate missing context:

<!-- released-context-quickstart:start -->
```python
import json
from asof_guard import Corpus, make_query_plan, capture_context_suite, grade_context_suite
from toolslice import ContractError, project_batch_payload

corpus = Corpus.from_json([
    dict(source_id="old", fact="refund_days", value=30,
         effective_from="2026-01-01", known_from="2025-12-01",
         known_to="2026-03-15"),
    dict(source_id="corrected", fact="refund_days", value=30,
         effective_from="2026-01-01", known_from="2026-03-15"),
])
plan = make_query_plan(corpus, [
    dict(fact="refund_days", effective_on="2026-02-10", known_on="2026-02-10")
])
# Originating requests recorded before dispatch, separate from completed results.
expected = [dict(call_id="policy-1", tool="policy"),
            dict(call_id="status-1", tool="status")]
calls = [
    dict(call_id="policy-1", tool="policy",
         source=dict(source_id="old", value=30, trace="diagnostic " * 100)),
    dict(call_id="status-1", tool="status", source=dict(ready=True)),
]

for keep_id in (True, False):
    fields = {"value": {"type": "integer"}}
    if keep_id:
        fields["source_id"] = {"type": "string"}
    policies = {
        "policy": {"type": "object", "fields": fields},
        "status": {"type": "object", "fields": {"ready": {"type": "boolean"}}},
    }
    payload = project_batch_payload(calls, policies, expected_calls=expected,
                                    max_bytes=200)
    evidence = next(item["output"] for item in json.loads(payload)
                    if item["call_id"] == "policy-1")
    observations, contexts = capture_context_suite(
        corpus,
        lambda query: {
            # Fixed scripted response for this one planned query.
            "response": dict(status="answer", value=30, source_ids=["old"]),
            # Read actual projected bytes; never infer IDs from the answer.
            "context_source_ids": [evidence["source_id"]] if "source_id" in evidence else [],
        },
        query_plan=plan,
    )
    report = grade_context_suite(corpus, observations, contexts, query_plan=plan)
    print(keep_id, report["summary"]["base_passed"], report["summary"]["passed"])

try:
    project_batch_payload(calls[:1], policies, expected_calls=expected, max_bytes=200)
except ContractError:
    print("Incomplete call batch refused")
else:
    raise AssertionError("Missing tool result was silently accepted")
```
<!-- released-context-quickstart:end -->

```text
True 1 1
False 1 0
Incomplete call batch refused
```

Both answers are historically correct, but only the first has the cited
version in context. Call coverage also refuses a missing tool result before
projection. It does not authenticate calls, source documents or model use.

## Full fixture replay

The fixture tool retrieves eligible records and produces evidence cards
containing each record's value and source ID, plus an illustrative verbose
diagnostic trace. The application defines evidence context as the cards,
not diagnostic metadata. We compare three policies:

- Raw: all cards and the diagnostic trace.
- Preserve: projected cards retain the value and source ID.
- Drop ID: projected cards retain the value only.

In both projected modes the capture reads the cards **after** the actual
ToolSlice bytes are produced and decoded. It never fills in missing IDs
from the model answer, the raw tool result or the reference labels.
All emitted scripted answers remain correct, including citation eligibility.

| Fixture | Compact raw bytes | Preserve-ID bytes | Ordinary passes (all modes) | Context+evidence: preserve | Context+evidence: drop ID |
| --- | ---: | ---: | ---: | ---: | ---: |
| Synthetic | 31,556 | 1,388 | 36/36 | 36/36 | 11/36 |
| Archived PEP 719 | 174,658 | 6,710 | 132/132 | 132/132 | 78/132 |

The preserving policy reduces total illustrative compact JSON from
206,214 to 8,098 bytes (96.1%) while retaining 168/168 combined checks.
The ID-dropping policy fails 79 answerable cases despite all 168 ordinary
value and evidence checks passing. Abstention cases still pass where no
citation is expected and context is captured. All modes have exact query
coverage. These are compact fixture payload bytes, not API charges, prompt
token usage, model accuracy or production savings.

## Reproduce

After installing both published wheels above, copy the examples out of a
source checkout to an independent scratch directory, so the package imports
come from the installed distributions rather than checkout source:

```sh
scratch=$(mktemp -d)
cp -r examples "$scratch/"
cd "$scratch"
python -m examples.cross_project.context_projection examples/corpus.json --value-type integer
python -m examples.cross_project.context_projection examples/pep719/corpus.json --value-type string
```

The CI job runs these exact replays using both published packages and checks
all 168 cases, the byte counts, exact coverage and the fixed-answer contrast.
The development integration tests remain separate.

If the intended projection exceeds its budget, the replay refuses the
whole capture instead of fabricating evidence or sending the full raw data.
In an actual RAG system, independently capture IDs in the evidence context
and responses from the same run and use the
[context-aware CI gate](../CONTEXT.md). Neither project authenticates the
capture, proves that the model causally used the evidence, or validates
semantic entailment. Authorization and full end-to-end evaluation remain
the application's responsibility.

For the original response-only two-project example, see [the v0.2.0 quickstart](README.md).
