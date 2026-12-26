# Add AsOf Guard to an existing pytest suite

If your project already runs Python tests in CI, you do not need another
test runner. Use AsOf Guard's capture and grading APIs in a regular pytest test.
The included example is a single complete-suite check, separate from AsOf
Guard's own unit tests. It uses synthetic data and no model calls.

From a development checkout containing this guide, in a fresh virtual
environment:

```sh
python -m pip install pytest==9.2.0 .
python -m pytest -q examples/pytest_demo/test_evidence.py
# 1 passed
ASOF_DEMO_MODE=effective-only python -m pytest -q examples/pytest_demo/test_evidence.py
# 1 failed: 27/36 correct values but 15/36 correct evidence/full passes.
```

The environment variable chooses the deliberately incorrect retrieval mode.
In PowerShell, set `$env:ASOF_DEMO_MODE = "effective-only"` before the command
and remove it afterward. Use `python -m pytest` from the checkout root to
import the example modules.

The [test implementation](pytest_demo/test_evidence.py) captures all queries
against the independent reference manifest and grades complete coverage. It
only passes if every case has the required value and evidence, including
expected abstentions. The failure message summarizes counts and fixed
diagnostics instead of printing raw answers.

To adapt it:

```python
import pytest
from asof_guard import capture_suite, grade_suite, markdown_summary

def check_pipeline(corpus, respond):
    # corpus: independently maintained, validated evidence manifest
    # respond(query): your actual read-only app callback returning a response dict
    observations = capture_suite(corpus, respond, limit=100)
    report = grade_suite(corpus, observations, require_complete=True, limit=100)
    if not report["coverage"]["complete"] or report["summary"]["passed"] != report["summary"]["total"]:
        pytest.fail(markdown_summary(report), pytrace=False)
```

Call the function from a test with your actual application, not an oracle
that returns the expected response. Run the test against disposable or
read-only inputs, bound the request count and cost, and keep logs and actual
observations inside your intended trust boundary. Pytest can show local
variables in failure reports, so review pytest options and failure output
before sharing test logs. Do not let test selection, xfail/skip markers, or
CI job exceptions silently bypass the regression. The core package itself
remains dependency-free; pytest is only needed for this example.
