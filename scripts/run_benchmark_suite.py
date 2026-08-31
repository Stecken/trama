#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trama.benchmark_suite import build_benchmark_suite
from trama.lower import lower_program
from trama.parser import parse_program


def main() -> int:
    source_path = Path("examples/testcpu.trama")
    graph = lower_program(parse_program(source_path.read_text(encoding="utf-8"), filename=str(source_path)), entry="testcpu")
    memory_path = Path("examples/testcpu_load_store.trama")
    memory_graph = lower_program(parse_program(memory_path.read_text(encoding="utf-8"), filename=str(memory_path)), entry="testcpu")
    report = build_benchmark_suite(graph, memory_graph)
    path = Path("build/benchmark_suite.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"benchmark suite: {report['status']} cases={len(report['cases'])} -> {path}")
    return 0 if report["status"] == "passed_diagnostic" else 1


if __name__ == "__main__":
    raise SystemExit(main())
