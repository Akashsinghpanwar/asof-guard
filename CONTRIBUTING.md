# Contributing to AsOf Guard

We especially welcome reproducible cases where an answer appears correct but
the cited version was unavailable at the requested point in time.

## Report a regression

Open a GitHub issue with:

1. Python and AsOf Guard version (or commit SHA).
2. A minimal **synthetic or openly licensed** corpus with effective and
   knowledge dates, the exact query, and the actual structured response.
3. The result from `asof-guard check corpus.json query.json response.json`,
   and an explanation of why the expected citation or abstention differs.

Do not include employer material, credentials, personal records, production
traces or data you cannot redistribute. A synthetic reproduction is preferred.

## Local development

```sh
git clone https://github.com/Akashsinghpanwar/asof-guard.git
cd asof-guard
python -m pip install -e .
python -m unittest discover -s tests -v
python -m examples.retrieval_demo --mode as-of > observations.json
python -m asof_guard suite examples/corpus.json observations.json --require-complete
```

Add a regression test for changes to contracts, boundary generation, or
grading. Keep prior public examples working, preserve exact version IDs,
and avoid external services in default tests. Explain any third-party code
or data license with the contribution. By contributing, you agree the
contribution can be distributed under the repository's MIT license.
