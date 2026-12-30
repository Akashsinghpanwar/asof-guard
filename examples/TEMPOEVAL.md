# Add a version-eligibility gate alongside temporal retrieval metrics

[TempoEval](https://github.com/DataScienceUIBK/tempoeval) evaluates temporal
retrieval, generation and reasoning. Its focus-time precision uses year
overlap and its gold-based recall checks curated document IDs. Both are
useful measurements; a point-in-time regression adds a different contract:
no cited or uncited evidence unavailable at the requested knowledge cutoff.

An original synthetic counterfactual uses two editions of a 30-day refund
policy, both effective January 1, 2026. The first was known June 3 and
superseded June 25; the query cutoff is June 20. All three scripted answers
return the same value. There are no model calls.

| Context condition | Focus-year precision | Gold-ID recall | Correct value | Eligible citation | Strict context |
| --- | ---: | ---: | --- | --- | --- |
| Only eligible edition | 1.0 | 1.0 | Yes | Yes | Pass |
| Only later edition, cited | 1.0 | 0.0 | Yes | No | Fail |
| Both editions, only eligible cited | 1.0 | 1.0 | Yes | Yes | Fail |

The first metric measures overlap, not exact dates; gold-ID recall correctly
detects the second condition because the eligible ID is absent. Recall can
still be perfect in the third condition (recall does not penalize extra
results). The strict AsOf Guard gate rejects the uncited later edition because
its independently captured input ID is known only after the cutoff.

From a fresh development checkout and isolated Python 3.12 environment:

```sh
python -m pip install . 'tempoeval==0.1.0'
python -m examples.tempoeval_demo
python -m unittest discover -s tests -p test_tempoeval_demo.py -v
```

See the [original TempoEval implementation](https://github.com/DataScienceUIBK/tempoeval/blob/5562e92fdd150c3c1f1211d1e00a63a3eef85902/tempoeval/metrics/retrieval/temporal_precision.py)
and [gold-based recall implementation](https://github.com/DataScienceUIBK/tempoeval/blob/5562e92fdd150c3c1f1211d1e00a63a3eef85902/tempoeval/metrics/retrieval/temporal_recall.py).
This is one controlled example of two particular metrics, not a benchmark of
TempoEval's other metrics or judges, and not a claim of overall superiority.
The strict gate requires a trusted edition manifest, complete captured IDs,
and their accurate known-from dates. Use each metric for its intended task.
TempoEval is optional and is not a dependency of AsOf Guard.
