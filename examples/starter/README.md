# Add a historical citation gate to your own project

Copy this small starter into your project. It uses the published **v0.3.0**
wheel and action, not a moving development build. Python 3.10+ is enough
to run locally. No API key, model call, or vector database is required.

Even a correct answer with an eligible citation can be misleading if the
quoted version never reached the model. Run the same eight scripted responses
against three different independently recorded input contexts:

| Input context | Ordinary evidence gate | Context gate |
| --- | ---: | ---: |
| Eligible IDs, intact | 8/8 | 8/8 |
| Latest revision only | 8/8 | 6/8 |
| IDs removed in projection | 8/8 | 5/8 |

The five no-evidence cases are valid abstentions. These are synthetic,
deterministic counterfactuals, not measured LLM accuracy.

## Run locally

Download or copy this directory into an empty directory. In a fresh Python
environment with these files:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.3.0/asof_guard-0.3.0-py3-none-any.whl#sha256=48e520d542e0c270d2e20da0dd514914699d3e0d09e918736c3e03b2724b64ee'
python run_context_capture.py good
asof-guard context-suite corpus.json good/observations.json good/contexts.json
# Exit 0: 8/8 full passes.

python run_context_capture.py bad --mode latest
asof-guard context-suite corpus.json bad/observations.json bad/contexts.json
# Exit 1: 6/8; the ordinary grade still passes all 8.

python run_context_capture.py stripped --mode removed-ids
asof-guard context-suite corpus.json stripped/observations.json stripped/contexts.json
# Exit 1: 5/8; the ordinary grade still passes all 8.
```

Use a new output directory for every run. The two capture files belong to
the same execution. To see the simpler version-only demonstration, run
`python run_capture.py --latest-only > bad-version.json`, then
`asof-guard suite corpus.json bad-version.json --require-complete` (5/8).
The original v0.2.0 starter remains available at the
[immutable release tag](https://github.com/Akashsinghpanwar/asof-guard/tree/v0.2.0/examples/starter).

## Add the gate to your GitHub repository

1. Copy `corpus.json`, `run_capture.py` and `run_context_capture.py`
   into `asof-regression/`.
2. Copy [workflow.yml](workflow.yml) to
   `.github/workflows/historical-citations.yml`.
3. Replace the toy manifest with your independently maintained reference
   and replace `call_application` with a read-only test call to your pipeline.
   Return the actual structured response **and** the source IDs recorded after
   retrieval, reranking, and serialization, from that same execution:

   ```python
   return {"response": actual_response, "context_source_ids": actual_visible_ids}
   ```

   Never derive visible IDs from the answer or gold labels. The toy callback
   deliberately holds scripted answers fixed; that is not how to run an LLM.
4. Commit the changes. The action is pinned to the exact released v0.3.0
   commit, emits JUnit XML, and fails on either missing coverage or
   incorrect/missing citations. A valid response whose evidence was not
   in the recorded context also fails.

A real application must set its own data-access permissions, model cost,
timeouts and retry policy. Do not upload private manifests or production logs
to public repositories. Context membership is not semantic entailment,
authentication, or proof that a model reasoned from a cited document.
