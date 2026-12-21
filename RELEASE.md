# Preparing a Python release

The checks below build distributions locally. Push and pull request checks have read-only permissions. Only the manually started [publish workflow](.github/workflows/publish.yml) can upload a package.

1. Confirm the version in `pyproject.toml`. Check the project name and publishing rights on PyPI, verify that both archives contain the MIT license, and review the source diff. A missing project page does not guarantee that a name is available.
2. From a clean checkout, use a fresh virtual environment and an empty output directory. Run these commands at the repository root.

```bash
python -m pip install -e '.[build]'
python -m unittest discover -s tests -v
python -m build
python -m twine check --strict dist/*
python -m zipfile -l dist/*.whl
tar -tzf dist/*.tar.gz
```

The default build produces the source distribution first and builds the wheel from it. Check that the wheel includes only the client, MIT license and package metadata. Examples and tests belong in the source distribution. Review the rendered README links and dependencies.

3. Install the wheel into a second, clean environment and test outside the source tree.

```bash
repo="$PWD"
python -m venv .wheel-check
source .wheel-check/bin/activate
python -m pip install dist/*.whl
python -m pip check
cd "$repo/.wheel-check"
python -I -m unittest discover -s "$repo/tests" -v
python "$repo/examples/wind_revisions.py"
python "$repo/examples/catalog_discovery.py"
```

The final command reads public metadata. No token is needed. Check all supported Python versions in CI. Keep publishing credentials outside the repository.

## Publish from main

For initial setup, restrict the GitHub environment `pypi` to the `main` branch. Register a [pending Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) under a verified PyPI account. Use project `gribstream`, owner `GribStream`, repository `python-client`, workflow `publish.yml` and environment `pypi`. The first successful upload creates the project. Subsequent releases reuse the publisher.

1. After release approval, confirm the checks passed on the reviewed `main` commit. Copy its full 40-character SHA.
2. Open **Actions → Publish Python distributions → Run workflow**. Select `main` and enter the exact version from `pyproject.toml` and the reviewed SHA. The build stops if the branch moved or the version differs.
3. The build job creates both archives, records SHA-256 checksums and tests the installed wheel. A separate job authenticates with PyPI using GitHub OIDC and publishes those artifacts. No stored PyPI API token is needed.
4. Compare the hashes in the build log with the files on PyPI. Install `gribstream==<version>` in a fresh environment and run the public catalog example. If an upload failed partway through, inspect which files PyPI accepted before attempting a retry.
