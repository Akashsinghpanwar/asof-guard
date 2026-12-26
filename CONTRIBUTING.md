# Contributing to AsOf Guard

We especially welcome reproducible cases where an answer appears correct but
the cited version was unavailable at the requested point in time.

## Report a regression

Use the [reproducible regression form](https://github.com/Akashsinghpanwar/asof-guard/issues/new/choose) with:

1. Python and AsOf Guard version (or commit SHA).
2. A minimal **synthetic or openly licensed** corpus with effective and
   knowledge dates, the exact query, and the actual structured response.
3. The result from `asof-guard check corpus.json query.json response.json`,
   and an explanation of why the expected citation or abstention differs.

Do not include employer material, credentials, personal records, production
traces or data you cannot redistribute. A synthetic reproduction is preferred.

## Give feedback without writing code

Use the same issue chooser to share an integration need, or report what
prevented you from running the example. Be specific about the historical
question, versioned data, storage/framework and desired output. You do not
need to share private documents or user records.

## Small contributions to start with

- **A new source fixture:** choose a small public-domain or openly licensed
  versioned document. Preserve immutable source URLs, hashes, license,
  recorded-time semantics and a same-value/wrong-version boundary case.
  Document any deliberately narrowed scope and add reproducible offline tests.
- **An integration example:** connect an existing read-only retrieval
  framework to `capture_suite` or `capture_suite_async`. Capture actual
  emitted citations, show failing and passing suites with complete coverage,
  and test against the pinned optional SDK with no model credentials.
- **A reproducibility improvement:** run the pinned quickstart from a clean
  environment and report confusing steps or platform-specific errors with
  exact version/commit and command. Documentation fixes are welcome.

Discuss the scope in an issue first for larger changes. A contribution
should solve a concrete developer need rather than add new dependencies
or features solely to grow the feature list.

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
