# A chatbot that doesn't see outdated policy cards

Imagine a travel-expense chatbot retrieving historical daily allowance
policies from SQLite. The January allowance expired, a February policy
was recorded late, and a March correction kept the amount unchanged.
A correct answer can still be influenced by a wrong version visible in
its prompt. This single file demonstrates how to test that boundary.

The data is fictional. The query uses real in-memory SQLite and serialized
cards, but the answer is scripted to isolate the context policy. No model,
account, API key or production database is used. This is a regression
example, not an estimate of chatbot error rates.

## Run locally

Requires the v0.6.0 release or the current development checkout. In a fresh directory, save [run_capture.py](run_capture.py) and install the verified release wheel:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.0/asof_guard-0.6.0-py3-none-any.whl#sha256=c0ef359ac1ab4f0c249f5ab124a456d7f89a252e45f02b247db49963113ec3cb'
python run_capture.py clean
python run_capture.py stale --mode stale
python run_capture.py future --mode future
asof-guard context-suite clean/corpus.json clean/observations.json clean/contexts.json --plan clean/plan.json --require-capture-id --require-eligible-fact-context --format markdown
asof-guard context-suite stale/corpus.json stale/observations.json stale/contexts.json --plan stale/plan.json --require-capture-id --require-known-context --format markdown
asof-guard context-suite stale/corpus.json stale/observations.json stale/contexts.json --plan stale/plan.json --require-capture-id --require-eligible-fact-context --format markdown
```

| Context supplied | Correct answers and citations | No future/unknown IDs | Only eligible queried-fact IDs |
| --- | ---: | ---: | ---: |
| Selected records | 6/6 | 6/6 | 6/6 |
| All known revisions | 6/6 | 6/6 | 1/6 |
| All revisions, including future | 6/6 | 1/6 | 0/6 |

The last command exits 1, even though every answer and citation is correct.
Both checks permit the known unrelated currency note. The stronger rule is
appropriate only when the application's contract promises eligible-only
versions of the queried fact. Some applications intentionally show history.

## Adapt it

Keep the reference manifest separately maintained. Replace the SQLite
application and scripted answer with your read-only test call; capture
the complete evidence IDs from the final serialized model input separately
from the actual answer. Use a new acquisition ID for each execution.
No opaque ID or digest proves provenance or textual entailment.

## Copy into GitHub Actions (v0.6.0)

1. Save [run_capture.py](run_capture.py), [corpus.json](corpus.json) and
   [plan.json](plan.json) in an `asof-regression/` directory.
2. Save [workflow.yml](workflow.yml) as
   `.github/workflows/historical-policy.yml`.
3. Push the files. The synthetic clean example should pass all six cases.
   To demonstrate a failure, temporarily append `--mode stale` to the
   capture step. All six answers and citations remain correct, but five
   cases fail the stronger context rule. Restore clean mode afterwards.
4. Replace the synthetic capture with your own test application. Maintain
   the trusted corpus and query-only plan separately from candidate output.
   Review changes to these files and the workflow before merging.

The workflow pins the SDK wheel by SHA-256 and the action to the immutable
v0.6.0 release commit. It grades the captured observations and contexts
against the checked-in reference files, **not** the corpus or plan emitted
by the candidate. Removing a planned case or changing the candidate corpus
cannot silently redefine the gate.

The synthetic capture still carries its original reference for the local
demo; keep that reference consistent with independently reviewed fixtures
when adapting it. A CI gate is not a sandbox or a defense against a
contributor able to modify both the trusted fixtures and workflow; protect
these files with review rules appropriate to your project. No model calls
or secrets are required for the demo. Use read-only test accounts if
connecting a real service, never expose secrets to untrusted PR code, and
do not upload private evidence or raw model logs to a public repository.
