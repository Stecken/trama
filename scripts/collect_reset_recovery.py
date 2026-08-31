#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    log = args.out_dir / "reset_recovery.log"
    vcd = args.out_dir / "reset_recovery.vcd"
    passed = log.exists() and "TESTCPU_RESET_RECOVERY_PASS resets=2 transactions=2" in log.read_text(encoding="utf-8") and vcd.exists() and vcd.stat().st_size > 0
    result = {
        "schema": 1,
        "status": "passed" if passed else "failed",
        "claim": "digital_reset_and_request_edge_recovery_fixture",
        "resets": 2 if passed else None,
        "transactions": 2 if passed else None,
        "vcd": str(vcd),
        "limitations": ["digital RTL reset simulation does not model analog metastability or reset-tree skew"],
    }
    path = args.out_dir / "reset_recovery.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"reset recovery: {result['status']} -> {path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
