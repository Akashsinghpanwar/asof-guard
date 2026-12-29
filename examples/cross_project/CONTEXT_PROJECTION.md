# Shrink evidence cards without losing the citation identifier

Even a perfect answer and historically valid citation cannot establish that
the cited document was supplied in the evidence context. A projection policy
can retain document values but omit the ID needed to associate those values
with a particular version. The ordinary evidence gate would still pass if
the answer cites the expected version independently.

This **development** example uses ToolSlice v0.2.0's installed payload API
and AsOf Guard's new context-membership regression gate. It deliberately
holds every independently scripted response fixed while changing only
the evidence cards delivered in the serialized tool payload. This is a
controlled counterfactual, not an observed LLM result.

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

From the development checkout, in a fresh Python environment:

```sh
python -m pip install . 'https://github.com/Akashsinghpanwar/toolslice/releases/download/v0.2.0/toolslice-0.2.0-py3-none-any.whl#sha256=cd49d6e3b4e68e54b77bddd71dcc251d72127deb3065bc3eabb13f3b07cdc3ae'
python -m examples.cross_project.context_projection examples/corpus.json --value-type integer
python -m examples.cross_project.context_projection examples/pep719/corpus.json --value-type string
python -m unittest discover -s tests -p test_context_projection.py -v
```

If the intended projection exceeds its budget, the replay refuses the
whole capture instead of fabricating evidence or sending the full raw data.
In an actual RAG system, independently capture IDs in the evidence context
and responses from the same run and use the
[context-aware CI gate](../CONTEXT.md). Neither project authenticates the
capture, proves that the model causally used the evidence, or validates
semantic entailment. Authorization and full end-to-end evaluation remain
the application's responsibility.

For the stable released two-project example, see [the v0.2.0 quickstart](README.md).
