# Test outdated AI memory at the ranking boundary

A user asks what the support response SLA was on February 20. The original
24-hour plan expired February 1; the replacement (4 hours) arrived February
10, and a correction again saying 4 hours was recorded March 1. A simple
"newest first" strategy is also wrong for historical queries.

[Mem0 issue #7535](https://github.com/mem0ai/mem0/issues/7535) is a real report
about outdated memories ranking above updates. This separate, synthetic
replay uses the actual `mem0ai==2.2.1` hybrid `score_and_rank` function
with controlled semantic scores at its ranking seam. It does not reproduce
the reporter's embedding experiment, run a vector store, or propose a change
to Mem0. It targets applications that promise historical evidence, rather
than ordinary conversational relevance ranking.

## Run the example

Download [replay.py](replay.py) and use Python 3.10+ in a new environment.
Install the pinned packages (no API keys required):

```sh
python -m pip install 'mem0ai==2.2.1' 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.1/asof_guard-0.6.1-py3-none-any.whl#sha256=78aaf6d6434b72d59986fee1dd15eae0ffb67e2d18589d77cfd15cf87762d5db'
python replay.py
```

From this repository, the second command can be replaced with
`python -m examples.mem0_ranking.replay`. The replay disables Mem0 telemetry,
uses a temporary configuration directory, calls only the local ranker,
and uses a scripted reader of the serialized retrieval output.

| Retrieval strategy | Correct values | Exact evidence | Strict passes |
| --- | ---: | ---: | ---: |
| Mem0 relevance top 1 | 2/8 | 2/8 | 2/8 |
| Latest recorded first | 4/8 | 2/8 | 2/8 |
| Mem0 top 1, then filter | 4/8 | 4/8 | 4/8 |
| Filter both time axes, then Mem0 top 1 | 8/8 | 8/8 | 8/8 |

Filtering after top 1 excludes the old item but cannot recover a newer
eligible candidate already discarded by ranking. The latest-only reader
sometimes returns the right number from a future edition. No model
hallucination or model-accuracy statistic is implied; these are eight
explicitly constructed boundary cases with fixed scores.

## Apply the pattern in a real agent

1. Preserve an immutable ID per revision and independently reviewed effective
   and knowledge intervals. A generic `created_at` value doesn't prove
   when a fact applied or when a correction became available.
2. Apply eligibility filters at acquisition, **before** candidate/score
   truncation. Filtering a shortlist after vector search can still starve
   the eligible candidates. This example starts with the complete synthetic
   pool; it does not verify a production database filter or complete recall.
3. Independently capture the source IDs actually serialized into model input.
   Run a suite against trusted historical labels, including late arrivals,
   exact correction boundaries and no-evidence gaps.

The optional same-fact context gate is only appropriate when the application
promises to exclude obsolete revisions; history may be legitimate background.
See the [memory replay](../agent_memory/README.md) for uncited context failures
and [CI starter](../eligible_starter/README.md) for a complete deployment gate.
