# Add a historical citation gate to your own project

This is a small, copyable starter kit for the published **v0.2.0** release,
not a moving development build. It needs only Python 3.10+, Git, and the
released package. No model, API key, network service or vector store is
called by the test.

Two synthetic policy revisions both say 30 days. A latest-only retriever
can give the right number while citing a revision not known at the
requested cutoff. We test the actual returned source ID at each boundary.

## Run locally

Download this starter directory (or clone this repo and copy the directory)
and run from any directory containing these files:

```sh
python -m pip install 'git+https://github.com/Akashsinghpanwar/asof-guard.git@v0.2.0'
python run_capture.py --latest-only > bad.json
asof-guard suite corpus.json bad.json --require-complete --format markdown
# Exit 1: 5 of 8 full passes.

python run_capture.py > good.json
asof-guard suite corpus.json good.json --require-complete --format markdown
# Exit 0: 8 of 8 full passes.

asof-guard compare corpus.json bad.json good.json
# Exit 0: no new value or evidence failures.
```

The included callback implements independent synthetic retrieval; the
evaluator calculates its own expected decisions. It is not an LLM
accuracy test or a production retriever.

## Add the gate to your GitHub repository

1. Copy `corpus.json` and `run_capture.py` into `asof-regression/`.
2. Copy [workflow.yml](workflow.yml) to
   `.github/workflows/historical-citations.yml` in your own repo.
3. Replace the toy records with an independently maintained version
   manifest and replace `respond` with a read-only test call to your
   application. Preserve the actual citation IDs returned by the pipeline;
   do not reconstruct IDs from the reference manifest.
4. Commit those changes. The workflow captures generated boundary queries
   and runs the published action pinned to the exact v0.2.0 commit, producing
   JUnit XML. Missing queries and incorrect values or evidence fail CI.

A real application must set its own data-access permissions, model cost
limits, timeout and retry policy. Do not put private manifests, secrets,
or production logs in a public repository. The grade checks structured
scalar values and exact source IDs, not semantic entailment or source
authenticity. For a later development-only feature such as custom query
plans, use a separately reviewed pinned development snapshot.
