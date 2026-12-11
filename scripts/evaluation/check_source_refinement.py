#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from trama.refinement import check_source_tnet_refinement, write_refinement_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Differentially check source to TNet refinement")
    parser.add_argument("--seed", type=int, default=20260831)
    parser.add_argument("--cases", type=int, default=200)
    parser.add_argument("--output", default="build/source_tnet_refinement.json")
    args = parser.parse_args()
    report = check_source_tnet_refinement(args.seed, args.cases)
    write_refinement_report(Path(args.output), report)
    print(f"source/TNet refinement: {report['status']} cases={report['cases']} seed={report['seed']}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
