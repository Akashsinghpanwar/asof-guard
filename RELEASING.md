# Maintainer release checklist

The public GitHub tags `v0.1.0`, `v0.2.0`, `v0.3.0`, `v0.4.0`, `v0.5.0`, `v0.6.0` and `v0.6.1` are immutable.
The latest published alpha release is v0.6.1 at
`31f5ef7c158ab8a71d20a25e8e8c7858159eee73`; its wheel, source package
and checksums were downloaded and verified after publishing. Release candidates are staged
separately until approved. No PyPI upload has been made.

## 1. Verify a clean candidate

- Start from a clean checkout at a reviewed commit and confirm the full
  Python matrix, package, action, playground and optional SDK CI are green.
- Fix release notes and choose the intended release version only when the
  maintainer has approved the exact release. Keep `pyproject.toml` and
  `asof_guard.__version__` consistent. Never reuse an uploaded version.
- Build and inspect the wheel and source distribution in a fresh environment.
  The default runtime remains dependency-free. Examples use separately
  installed optional SDKs, not mandatory runtime packages.

```sh
python -m venv .release-venv
# Activate the environment, then from the repository root:
python -m pip install build twine
python -m unittest discover -s tests -v
python -m build
python -m twine check --strict dist/*
python tests/verify_distribution.py dist/*.whl dist/*.tar.gz
```

Use an empty `dist/` for a release build (do not mix earlier artifacts).
Install the wheel in a second clean environment; from outside the checkout,
verify `asof-guard --help` and the synthetic correct/wrong responses, plus
complete PEP 719 replay and paired comparison CLI. The wrong and reverse
comparison must exit 1. Confirm package version and distribution metadata
agree. Verify the source archive contains all pinned fixture, tutorial,
playground generation, and test sources. Record SHA-256 hashes and the
exact tested commit for the approved artifacts. The content gate compares
all tracked runtime, documentation, examples, and tests with the two archives;
CI also runs the dependency-free suite in an extracted source distribution.

## 2. Publish only with maintainer approval

For GitHub, create a new tag and release for the exact validated commit only
after review. The notes should distinguish real archival fixture results
from model performance; include limitations and pinned quickstart.

For potential future PyPI distribution, use
[Trusted Publishing](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
instead of long-lived upload credentials. A PyPI maintainer account and a
pending trusted publisher for the exact repository owner/name, approved
workflow filename and (recommended) protected release environment are required.
The publish job should have narrowly scoped OIDC permissions and publish
only the artifacts built and tested in the same release run. Follow
[PyPI's official publishing guide](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
Do not put secrets in this repository or request tokens in an issue.
A public package lookup returning 404 is not a reservation of a project name.

This repository has no automatic upload workflow. Do not trigger or
configure external distribution until the maintainer approves the exact
destination, package name/version and artifact set. After a successful
publication, verify package metadata and a clean installation from the
public registry before adding a registry installation command to the README.

## 3. Optional GitHub Marketplace listing

The repository already ships a public composite action with no external
runtime dependencies or model calls. Its name, metadata and branding are
prepared for review, but no Marketplace listing is claimed. Verify the
action name is available in GitHub's release form, confirm the repository
meets its current requirements and review the listing category and exact
release commit. The repository owner must accept any required Marketplace
Developer Agreement and complete authentication themselves.

Proposed listing: **AsOf Guard evidence regression**. Testing use case:
fail CI when historical AI answers cite the wrong version, omit required
evidence, or include information unavailable at the requested cutoff.
The README's quickstart and strict starter show controlled fixtures, not
production model-accuracy claims. Choose a testing or CI category from the
available options, not an AI accuracy or security certification claim.

Use the [official Marketplace publication guide](https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace)
and [action metadata reference](https://docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax).
Separate approval is required for the specific release and public listing;
never change an existing release's tag or publish simply to test eligibility.
