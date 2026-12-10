# Preparing a TRAMA release

The project version is set in `trama/__init__.py` and is read by both the
CLI and the package builder. Keep that value, the changelog heading, and the
intended `vX.Y.Z` tag aligned.

## Validate and build locally

From an activated development environment, run the unit tests and the pinned
EDA reproduction. Review the [claims matrix](CLAIMS_MATRIX.md) and ensure the
release notes describe the tested scope. Keep temporary outputs under `build/`.

```sh
python -m unittest discover -s tests
docker compose build eda
docker compose run --rm eda bash scripts/reproduce_testcpu.sh
python -m pip install build twine
python scripts/build_release.py
```

The builder writes a wheel, a source archive, and `SHA256SUMS` under
`dist/<version>/`. It uses the standard Python build frontend and validates
both distributions with Twine. The wheel includes the SystemVerilog library.
The source archive also includes the examples, tests, and formal and EDA
recipes. Install the wheel in a fresh environment and run `trama --version`
and the [quick-start example](../README.md#quick-start) before publication.

The `Release artifacts` workflow builds these files for version tags and
manual runs. Each workflow run exposes its output as an Actions artifact.
The `EDA reproduction` workflow uploads the summary and manifest from a
separate manual run when evidence from the pinned image is needed.

## Create a GitHub release draft

After reviewing the version commit and distribution terms, create an
annotated tag on that commit. The commands below show 2.12.0 as an example
and require authenticated access to push the tag and create a release draft.

```sh
git tag -a v2.12.0 -m "TRAMA 2.12.0"
git push origin v2.12.0
gh release create v2.12.0 --verify-tag --draft --title "TRAMA 2.12.0" \
  --notes-file docs/releases/v2.12.0.md dist/2.12.0/*
```

Review the draft and verify the uploaded files against `SHA256SUMS` before
publishing it. Keep raw VCDs, GDS, and tool build directories outside the
package. When distributing an evaluation artifact, preserve its tool versions,
manifest, and [claim scope](CLAIMS_MATRIX.md).

See the [GitHub CLI release manual](https://cli.github.com/manual/gh_release_create)
and the [Python packaging flow](https://packaging.python.org/en/latest/flow/).
