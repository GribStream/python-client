# Preparing a Python release

The checks below build distributions locally. CI has read-only permissions and never publishes a package.

1. Confirm the version in `pyproject.toml`. Check the project name and publishing rights on PyPI, confirm licensing with the repository owner, and review the source diff. A missing project page does not guarantee that a name is available.
2. From a clean checkout, use a fresh virtual environment and an empty output directory. Run these commands at the repository root.

```bash
python -m pip install -e '.[build]'
python -m unittest discover -s tests -v
python -m build
python -m twine check --strict dist/*
python -m zipfile -l dist/*.whl
tar -tzf dist/*.tar.gz
```

The default build produces the source distribution first and builds the wheel from it. Check that the wheel includes only the client and package metadata. Examples and tests belong in the source distribution. Review the rendered README links and dependencies.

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

4. After explicit release approval, publish only the reviewed artifacts. Verify the distribution name, version and hashes on PyPI. Confirm `python -m pip install gribstream` in a fresh environment before making it the primary installation instruction. Update the README for the next release.
