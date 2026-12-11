#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trama.rtl_refinement import collect_tnet_rtl_refinement


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect bounded compositional TNet-to-RTL refinement evidence")
    parser.add_argument("--tnet-dir", type=Path, default=Path("build/testcpu"))
    parser.add_argument("--alu-formal-dir", type=Path, default=Path("build/testcpu_alu_formal"))
    parser.add_argument("--output", type=Path, default=Path("build/tnet_rtl_refinement.json"))
    args = parser.parse_args()
    result = collect_tnet_rtl_refinement(args.tnet_dir, args.alu_formal_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"TNet/RTL refinement: {result['status']} -> {args.output}")
    pipeline = result["pipeline_rtl_refinement"]
    print(f"TNet/RTL retirement comparison: {pipeline['status']}")
    core = result["program_core_refinement"]
    wrappers = {name: row["status"] for name, row in core["issue_wrappers"].items()}
    print(f"Programmable core: {core['status']}, issue wrappers: {wrappers}")
    return 0 if (result["status"] == "passed_bounded_compositional" and pipeline["status"] == "passed"
                 and core["status"] == "passed" and all(status == "passed" for status in wrappers.values())) else 1


if __name__ == "__main__":
    raise SystemExit(main())
