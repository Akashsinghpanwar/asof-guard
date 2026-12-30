# Gate temporal regressions alongside Ragas retrieval scores

[Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_precision/)
provides ID-based retrieval precision and
[recall](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_recall/).
Use those scores for retrieval evaluation. A deterministic, paired AsOf Guard
check adds an explicit knowledge-cutoff constraint to model-visible evidence.

In this original synthetic example, three refund policy editions share the
same value, 30 days. The query cutoff is June 20, 2026. Both runs cite June 3,
the single eligible edition. The baseline also includes the superseded May 3
edition as background; the candidate instead includes the not-yet-known
June 25 edition. Both have the same retrieved gold ID and one additional ID.

| Run | Ragas ID precision | Ragas ID recall | Value/evidence | Citation visible | Strict knowledge gate |
| --- | ---: | ---: | --- | --- | --- |
| Earlier background | 0.5 | 1.0 | Pass | Pass | Pass |
| Future background | 0.5 | 1.0 | Pass | Pass | Fail |

The retrieval scores are correct for their definitions. They do not encode
knowledge availability; the strict gate detects one newly failing case while
holding the scripted answer and citations fixed. Previously known historical
background need not itself be the current answer source.

From a fresh Python 3.12 development checkout:

```sh
python -m pip install 'ragas==0.4.4' 'langchain==1.7.1' 'langchain-core==1.9.8' \
  'langchain-community==0.4.2' 'langchain-openai==1.8.11' .
python -m examples.ragas_context_demo
python -m unittest discover -s tests -p test_ragas_context_demo.py -v
```

This example uses the actual Ragas 0.4.4 ID-based metrics without any model,
embedding, or provider call; it disables Ragas telemetry and LangChain tracing.
The metrics are complementary, not evidence of broad superiority over Ragas
or its other metrics. A trustworthy manifest and independent capture of every
actual model-facing evidence ID remain essential. This does not inspect
uncatalogued prompt text or prove evidence authenticity or causal use.
Ragas is optional and not a dependency of AsOf Guard. The 0.4.4 legacy ID
metric imports currently emit deprecation warnings; this is a pinned working
recipe, not a guarantee of future compatibility. The older 0.4.1 release
failed to import with the current LangChain Community 0.4.2 package.
