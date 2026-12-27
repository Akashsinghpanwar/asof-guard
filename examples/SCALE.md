# Boundary generation across many independent facts

Each fact can have multiple document versions. The date axes are generated
per fact, not as a global Cartesian product. The immutable corpus now caches
a read-only fact-to-record index, so generating or grading a query checks
the versions of that fact rather than scanning unrelated records. This is a
CPU optimization only; no change in case IDs, evidence rules, digest or
ambiguity ordering is intended. It does not speed up actual model/API calls.

## Reproduce a bounded synthetic workload

From a development checkout containing this example:

```sh
python -m examples.scale_demo --facts 2000 --repeats 3
```

This produces 2,000 independent fact records and 8,000 boundary queries.
The output includes the corpus digest, complete matrix digest, individual
durations and median generation time. No dependencies or model calls.
The script measures boundary generation only, excluding corpus construction
and result hashing.

A local Python 3.12 smoke benchmark on this synthetic workload compared the
previous full-scan code (commit `586c2231c4cb64d56d8020edf67f7d6a8b6574a1`)
to the indexed implementation. Both produced identical matrix SHA-256
`8d53486c94b2f4e56b34028ff90db74daecf46447ab3b8fb1635e10901c0a291` and corpus
SHA-256 `521a2f3b5b50e2c8badcf9a800eecc2e552c4530ac872d8113b7141973f43d7e`.
The deterministic difference for this fixture is 16,000,000 candidate
eligibility checks before versus 8,000 now. Actual runtime varies by
environment, record distribution and workload; measure it on your
own machine rather than assuming a fixed speedup.

To compare on your own machine, save the benchmark script outside your
checkouts, then run it with each checkout on Python's import path. For example,
from a shell in each respective checkout directory:

```sh
PYTHONPATH=. python /path/to/scale_demo.py --facts 2000 --repeats 3
```

The same digest and matrix size should be reported. This benchmark is a
deliberately favorable many-fact case; a corpus with one fact and many
versions still scans those versions per query. The boundary case limit
remains in force (10,000 by default); preview the matrix size and bound
any external calls before capture.
