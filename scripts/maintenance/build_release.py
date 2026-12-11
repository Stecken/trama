#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trama import __version__


def smoke_test_wheel(wheel: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="trama-wheel-") as temporary:
        environment = Path(temporary) / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        binaries = environment / ("Scripts" if os.name == "nt" else "bin")
        python = binaries / ("python.exe" if os.name == "nt" else "python")
        cli = binaries / ("trama.exe" if os.name == "nt" else "trama")
        subprocess.run([str(python), "-m", "pip", "install", "--no-deps", str(wheel)], cwd=temporary, check=True)
        reported = subprocess.check_output([str(cli), "--version"], cwd=temporary, text=True).strip()
        if reported != f"trama {__version__}":
            raise ValueError(f"unexpected installed CLI version: {reported}")

        output = Path(temporary) / "example"
        subprocess.run([
            str(cli), "compile", str(ROOT / "examples/elastic_route.trama"), "--entry", "elastic_route",
            "--simulate", str(ROOT / "examples/elastic_route.inputs.json"), "-o", str(output),
        ], cwd=temporary, check=True)
        if "module async_elastic_buffer #(" not in (output / "async_components.sv").read_text(encoding="utf-8"):
            raise ValueError("installed wheel did not generate the asynchronous library")
        simulation = json.loads((output / "simulation.json").read_text(encoding="utf-8"))
        if not simulation["quiesced"] or simulation["outputs"] != {"output": [8, 2, 3, 128, 1, 18, 34, 102, 65, 11]}:
            raise ValueError("installed wheel did not produce the expected example stream")

        subprocess.run([
            str(cli), "compile", str(ROOT / "examples/clocked_stream.trama"), "--sync-rtl", "--act-chp", "-o", str(output),
        ], cwd=temporary, check=True)
        if "module trama_sync_fifo" not in (output / "sync_top.sv").read_text(encoding="utf-8"):
            raise ValueError("installed wheel did not include the clocked FIFO")
        if "defproc trama_stream" not in (output / "stream.act").read_text(encoding="utf-8"):
            raise ValueError("installed wheel did not generate the ACT process")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build, validate, and hash TRAMA release distributions")
    parser.add_argument("--tag", help="verify that a release tag matches the package version")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / __version__)
    args = parser.parse_args()
    expected_tag = f"v{__version__}"
    if args.tag and args.tag != expected_tag:
        parser.error(f"tag {args.tag} must match {expected_tag}")

    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "build", "--outdir", str(output)], cwd=ROOT, check=True)
    wheel = output / f"trama-{__version__}-py3-none-any.whl"
    archive = output / f"trama-{__version__}.tar.gz"
    assets = (wheel, archive)
    subprocess.run([sys.executable, "-m", "twine", "check", "--strict", *(str(asset) for asset in assets)], check=True)
    smoke_test_wheel(wheel)

    checksums = output / "SHA256SUMS"
    checksums.write_text(
        "".join(f"{hashlib.sha256(asset.read_bytes()).hexdigest()}  {asset.name}\n" for asset in sorted(assets)),
        encoding="ascii",
    )
    print(f"TRAMA {__version__} distributions and SHA256SUMS -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
