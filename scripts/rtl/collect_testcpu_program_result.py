#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


PASS_RE = re.compile(
    r"TESTCPU_PROGRAM_RTL_PASS instructions=(?P<instructions>\d+) "
    r"final_pc=(?P<final_pc>\d+) flushes=(?P<flushes>\d+)"
)
STEP_RE = re.compile(
    r"^TESTCPU_PROGRAM_STEP pc=(\d+) op=(\d+) next_pc=(\d+) redirects=(\d+) "
    r"rw=([01]) rd=(\d+) rv=(\d+) mw=([01]) addr=(\d+) mv=(\d+)$",
    re.MULTILINE,
)


def collect_result(out_dir: Path) -> dict[str, Any]:
    log_path = out_dir / "testcpu_program.log"
    vcd_path = out_dir / "testcpu_program.vcd"
    log = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
    match = PASS_RE.search(log)
    checks = {name: int(value) for name, value in match.groupdict().items()} if match else {}
    retirement_trace = []
    for step in STEP_RE.finditer(log):
        pc, op, next_pc, redirects, reg_write, rd, reg_value, mem_write, address, mem_value = map(int, step.groups())
        retirement_trace.append({
            "pc": pc, "opcode": op, "next_pc": next_pc, "redirects": redirects,
            "register_write": {"rd": rd, "value": reg_value} if reg_write else None,
            "memory_write": {"address": address, "value": mem_value} if mem_write else None,
        })
    vcd_bytes = vcd_path.stat().st_size if vcd_path.exists() else 0
    complete = (
        match is not None
        and vcd_bytes > 0
        and len(retirement_trace) == checks["instructions"] == log.count("TESTCPU_PROGRAM_STEP ")
    )
    return {
        "schema": 1,
        "status": "passed" if complete else "failed",
        "claim": "fixture_bounded_program_driven_control_and_state_match_reference",
        "checks": checks,
        "executed_pc_trace": [step["pc"] for step in retirement_trace],
        "retirement_trace": retirement_trace,
        "vcd": {"path": str(vcd_path), "exists": vcd_path.exists(), "bytes": vcd_bytes},
        "log_path": str(log_path),
        "limitations": ["finite fixture evidence; arbitrary control decisions are covered separately by the formal component proof"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect machine-readable program-driven TestCPU RTL evidence")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    result = collect_result(args.out_dir)
    path = args.out_dir / "testcpu_program_result.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"program-driven RTL result: {path} ({result['status']})")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
