#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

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
    def compile_example(name: str):
        return lower_program(parse_program(Path("examples", name).read_text(encoding="utf-8")), entry="testcpu")
    graph = compile_example("testcpu.trama")
    memory_graph = compile_example("testcpu_load_store.trama")
    control_graph = compile_example("testcpu_branch.trama")
    result = fuzz_testcpu(graph, args.seed, args.cases, args.max_instructions, memory_graph, control_graph, graph_cases=args.cases // 4)
    write_fuzz_report(Path(args.output), result)
    print(f"fuzz: status={result['status']} arithmetic={result['cases']} memory={result['memory_cases']} control={result['control_cases']} graphs={result['graph_cases']} instructions={result['instruction_total']} mutations={result['mutations_detected']}/{result['mutations_total']}")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
