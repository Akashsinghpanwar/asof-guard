# One document edition may contain many different facts

A document's ID is not necessarily a sufficient citation ID. A versioned
policy may contain a refund window and an exchange window. Both can say
30 days, even after a revision. A citation to the same edition's exchange
section does not establish the refund window, and a document-level ID
alone does not establish which fact was cited.

AsOf Guard expects an independently verified **fact-version ID** for each
manifest record. Assign those IDs at indexing time and include them on the
actual evidence cards sent to the model. Keep document edition and link
metadata separately for displaying the human-readable source, for example:

```json
[
  {"document_edition":"returns-v1","source_id":"returns-v1/refund_days","fact":"refund_days","value":30},
  {"document_edition":"returns-v1","source_id":"returns-v1/exchange_days","fact":"exchange_days","value":30}
]
```

A real ingestion pipeline should use unique, stable fact-version IDs,
with collision-safe encoding or a trusted registry. The slash-delimited
IDs above are only for these fixed synthetic inputs. The independent
manifest also specifies effective and knowledge intervals and the value.
Do not expose the evaluator’s gold decision or expected citation as a
prompt field; the actual retrieved evidence may legitimately contain the answer.

## A copyable offline check

In the [example](multifact_document_demo.py), there are two document editions,
two facts per edition, and four explicitly planned queries on either side
of the March 15 publication boundary. Every possible answer value is
30 days. Run from the development checkout with Python 3.10+:

```sh
python -m pip install .
python -m examples.multifact_document_demo
python -m unittest discover -s tests -p test_multifact_document.py -v
```

| Independently recorded input and scripted response | Value | Correct citation | Citation visible | Known context | Full pass |
| --- | ---: | ---: | ---: | ---: | ---: |
| Exact fact-version IDs | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| Cite the other fact in the right edition | 4/4 | 0/4 | 4/4 | 4/4 | 0/4 |
| Cite only the parent document edition | 4/4 | 0/4 | 0/4 | 4/4 | 0/4 |
| Uncited future edition's other fact in context | 4/4 | 4/4 | 4/4 | 2/4 | 2/4 |
| Remove the cited card from input; hold answer fixed | 4/4 | 4/4 | 0/4 | 4/4 | 0/4 |

Each row covers all four planned queries, with independently recorded
serialized-context IDs and a fresh acquisition-time capture ID. The last
two variants deliberately hold scripted responses fixed. These are
controlled synthetic regressions, not an LLM accuracy benchmark.

## Use this with your own document or chunk index

1. Keep an immutable document edition ID and separately assign each
   evidence-bearing fact version a unique ID. Preserve these IDs through
   retrieval, chunk grouping, reranking, projection and prompt serialization.
2. Return the actual emitted fact-version citations from your application,
   not IDs looked up using the query and the reference oracle. If the
   application only emits document IDs, measure that as a citation-granularity
   gap; asking it to cite the fact-level cards is one way to fix it.
3. Capture context IDs after serialization/truncation, independently of
   the answer. For chunks carrying several cards, capture the IDs of
   the cards actually present rather than all facts in the parent edition.
4. Gate against the separately maintained reference with complete query
   coverage and, for catalogued evidence, strict knowledge availability.

The example does not extract facts from prose, prove that a claim is
supported by a passage, or authenticate an ID. Those are upstream
ingestion and evaluation responsibilities. Previously known background
about other facts is allowed by the strict availability gate; an unknown
ID or a fact first known after the cutoff is not.
