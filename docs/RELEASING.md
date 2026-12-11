# Preparing a TRAMA release

The project version is set in `trama/__init__.py` and is read by both the
CLI and the package builder. Keep that value, the changelog heading, and the
intended `vX.Y.Z` tag aligned.

```mermaid
flowchart TD
    changes["Unreleased changelog entries"] --> prepare["Prepare the next version on a branch"]
    prepare --> merge["Review and merge the version PR into main"]
    merge --> run["Run Release artifacts on main with create_draft enabled"]
    run --> build["Test and build the wheel and source archive"]
    build --> tag["Create or verify the tag at the tested commit"]
    tag --> draft["Upload packages and checksums to a draft"]
    draft --> publish["Review and publish on GitHub"]
```

## Prepare the next version

Record the user-facing changes under `Unreleased` in [CHANGELOG.md](../CHANGELOG.md).
On a branch for the version update, run the preparation command with `patch`,
`minor`, or `major`. Use `--dry-run` to preview the resulting version.

```sh
python scripts/maintenance/prepare_release.py patch
```

The command updates the package version, moves the unreleased entries into
the dated version section, and creates `docs/releases/vX.Y.Z.md` from those
entries. Review and merge these files through the usual pull request.

## Validate and build locally

From an activated development environment, run the unit tests and the pinned
EDA reproduction. Review the [claims matrix](CLAIMS_MATRIX.md) and ensure the
release notes describe the tested scope. Keep temporary outputs under `build/`.

```sh
python -m unittest discover -s tests
docker compose build eda
docker compose run --rm eda bash scripts/reproduce_testcpu.sh
python -m pip install build twine
python scripts/maintenance/build_release.py
```

The builder writes a wheel, a source archive, and `SHA256SUMS` under
`dist/<version>/`. It uses the standard Python build frontend and validates
both distributions with Twine. The wheel includes the SystemVerilog library.
The source archive also includes the examples, tests, and formal and EDA
recipes. Install the wheel in a fresh environment and run `trama --version`
and the [quick-start example](../README.md#quick-start) before publication.

## Create a GitHub release draft

After the version update is merged, open **Actions → Release artifacts → Run
workflow**. Select `main` and enable `create_draft`. The workflow tests the
selected commit, builds both packages, and verifies their checksums. It
creates the matching tag on that commit and a draft with the notes and all
three release files. An existing tag must point to the selected commit.
Rerunning the workflow refreshes the package files of an existing draft for
that tag. Published releases keep their existing files.

Review the draft and publish it from the Releases page. Manual runs with
`create_draft` disabled and version-tag pushes build Actions artifacts only.
The [EDA reproduction](tooling/DOCKER_EDA.md) workflow separately uploads its
summary and manifest.

To create a draft for a historical release, push an annotated tag on the
reviewed version commit and use the matching notes and packages. For example,
with the 2.12.0 commit checked out and authenticated push access:

```sh
git tag -a v2.12.0 -m "TRAMA 2.12.0"
git push origin v2.12.0
gh release create v2.12.0 --verify-tag --draft --title "TRAMA 2.12.0" \
  --notes-file docs/releases/v2.12.0.md dist/2.12.0/*
```

Verify manually uploaded files against `SHA256SUMS`. Keep raw VCDs, GDS, and
tool build directories outside the package. When distributing an evaluation
artifact, preserve its tool versions, manifest, and [claim scope](CLAIMS_MATRIX.md).

See the [GitHub CLI release manual](https://cli.github.com/manual/gh_release_create)
and the [Python packaging flow](https://packaging.python.org/en/latest/flow/).
