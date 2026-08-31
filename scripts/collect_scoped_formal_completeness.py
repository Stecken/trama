#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trama.proof_scope import collect_scoped_formal_completeness


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect completeness for the explicitly scoped RTL proof claim")
    parser.add_argument("--build-dir", type=Path, default=Path("build"))
    args = parser.parse_args()
    result = collect_scoped_formal_completeness(args.build_dir)
    path = args.build_dir / "scoped_formal_completeness.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"scoped formal completeness: {result['status']} -> {path}")
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
