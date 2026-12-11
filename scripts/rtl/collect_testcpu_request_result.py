#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


PASS_RE = re.compile(
    r"TESTCPU_REQUEST_RTL_PASS instructions=(?P<instructions>\d+) "
    r"registers=(?P<registers>\d+) memory=(?P<memory>\d+)"
)


def collect_result(out_dir: Path) -> dict[str, Any]:
    log_path = out_dir / "testcpu_request.log"
    vcd_path = out_dir / "testcpu_request.vcd"
    log = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
    match = PASS_RE.search(log)
    status = "passed" if match is not None and vcd_path.exists() and vcd_path.stat().st_size > 0 else "failed"
    counts = {name: int(value) for name, value in match.groupdict().items()} if match else {}
    return {
        "schema": 1,
        "status": status,
        "claim": "fixture_bounded_tnet_observables_match_request_edge_rtl",
        "checks": counts,
        "vcd": {"path": str(vcd_path), "exists": vcd_path.exists(), "bytes": vcd_path.stat().st_size if vcd_path.exists() else 0},
        "log_path": str(log_path),
        "limitations": [
            "the generated testbench checks one finite fixture, not every instruction sequence",
            "the request-edge RTL is not yet a delay-robust asynchronous implementation",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect machine-readable TestCPU request-edge RTL evidence")
    parser.add_argument("--out-dir", type=Path, default=Path("build/testcpu"))
    args = parser.parse_args()
    result = collect_result(args.out_dir)
    path = args.out_dir / "testcpu_request_result.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"request-edge RTL result: {path} ({result['status']})")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
