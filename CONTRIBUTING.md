# Contributing to TRAMA

## Set up a checkout

Use Python 3.10 or newer. Create a virtual environment, activate it, and install
the checkout in editable mode.

```sh
python -m venv .venv
# Linux and macOS
source .venv/bin/activate
# Windows PowerShell
# .\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m unittest discover -s tests
```

Run `trama doctor` to inspect the EDA tools available to your checkout.
[Docker EDA](docs/tooling/DOCKER_EDA.md) describes the pinned environment.
For compiler, RTL, or proof changes, run the TestCPU reproduction in that
environment and include the relevant report paths in the pull request.
The [scripts guide](scripts/README.md) lists the commands for individual stages.

```sh
docker compose build eda
docker compose run --rm eda bash scripts/reproduce_testcpu.sh
```

## Make a change

- Use the [open-work catalog](docs/PENDING_WORK.md) to find the current scope
  and completion criteria. Open a GitHub issue for a reproducible bug or a
  proposal that changes an interface or semantic rule.
- Start a branch from `main`. Keep commits focused so semantic, RTL, tooling,
  and documentation changes can be reviewed independently where practical.
- For an observed mismatch, include the smallest `.trama` source and input
  fixture that reproduce it. Add a targeted regression for changed behavior.
- Record the tool version, command, and scope of formal or physical evidence.
  Follow the [claims matrix](docs/CLAIMS_MATRIX.md) when updating conclusions.
- Put user-facing changes under `Unreleased` in [CHANGELOG.md](CHANGELOG.md).
  Keep generated output in `build/`. Release files are assembled separately.

## Open a pull request

Describe the behavior that changed, give the command used to verify it, and
link the relevant issue or pending-work item. Include report paths when a
test result depends on a specific fixture, technology, or solver. The GitHub
checks run the Python suite. The EDA reproduction can also be run manually
from Actions.

When reporting a suspect security issue, contact the maintainer privately
through GitHub’s security reporting feature if available for the repository.
