#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from trama.testcpu_order_proof import prove


def main() -> int:
    parser = argparse.ArgumentParser(description="Prove TestCPU TNet commit and cancellation safety")
    parser.add_argument("--output", type=Path, default=Path("build/testcpu_tnet_commit_proof.json"))
    args = parser.parse_args()
    try:
        proof = prove()
    except (OSError, ValueError) as exc:
        proof = {"status": "failed", "failure": str(exc)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(f"TestCPU TNet commit induction: {proof['status']} -> {args.output}")
    return 0 if proof["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
