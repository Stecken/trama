#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trama.fuzzing import fuzz_testcpu, write_fuzz_report
from trama.lower import lower_program
from trama.parser import parse_program


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic differential TestCPU fuzzing")
    parser.add_argument("--seed", type=int, default=20260830)
    parser.add_argument("--cases", type=int, default=200)
    parser.add_argument("--max-instructions", type=int, default=24)
    parser.add_argument("--output", default="build/testcpu_fuzz.json")
    args = parser.parse_args()
    source = Path("examples/testcpu.trama").read_text(encoding="utf-8")
    graph = lower_program(parse_program(source), entry="testcpu")
    result = fuzz_testcpu(graph, args.seed, args.cases, args.max_instructions)
    write_fuzz_report(Path(args.output), result)
    print(f"fuzz: status={result['status']} cases={result['cases']} instructions={result['instruction_total']} mutations={result['mutations_detected']}/{result['mutations_total']}")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
