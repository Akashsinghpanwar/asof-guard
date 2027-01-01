# AsOf Guard

**Catch the right answer cited to the wrong version.**

AsOf Guard is a deterministic, offline Python toolkit for testing
historical evidence in RAG and AI agents. It checks both the date a fact
applies and the cutoff by which the source was known. No mandatory runtime
dependencies, API key, external database or model judge.

- [Source repository](https://github.com/Akashsinghpanwar/asof-guard)
- [Interactive demo](https://akashsinghpanwar.github.io/asof-guard/)
- [Hugging Face playground](https://huggingface.co/spaces/akash018/asof-guard-playground)
- [Developer guide](https://github.com/Akashsinghpanwar/asof-guard/blob/main/GUIDE.md)
- [Report an issue](https://github.com/Akashsinghpanwar/asof-guard/issues)

## Quickstart

Install this early-alpha library in a fresh Python 3.10+ environment once publication is verified:

```sh
python -m pip install asof-guard==0.6.1
asof-guard demo
asof-guard demo --knowledge
```

The demos are scripted, deterministic fixtures. They are not measurements
of model accuracy or production failure rates.

## Python API

Two versions both say 30 days; the later correction was not known at the
time of the question.

```python
from asof_guard import Corpus, Query, grade

corpus = Corpus.from_json([
    dict(source_id="old", fact="refund_days", value=30,
         effective_from="2026-01-01", known_from="2025-12-01",
         known_to="2026-03-15"),
    dict(source_id="corrected", fact="refund_days", value=30,
         effective_from="2026-01-01", known_from="2026-03-15"),
])
query = Query.from_dict(dict(fact="refund_days",
                            effective_on="2026-02-10", known_on="2026-02-10"))
for source in ("corrected", "old"):
    result = grade(corpus, query, dict(status="answer", value=30,
                                      source_ids=[source]))
    print(source, result["value_ok"], result["evidence_ok"])
```

Expected output:

```text
corrected True False
old True True
```

Build independently reviewed evidence manifests, generate boundary queries,
capture actual cited IDs and optionally test independently captured model
context. Exact source identity is not proof of textual entailment or provenance;
the evaluator does not infer facts or dates from arbitrary documents.

License: MIT. Early alpha; preserve reference manifests and test your own
application before relying on it.
