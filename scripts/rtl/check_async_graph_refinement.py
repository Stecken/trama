#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from trama.cli import main as compile_trama


SEED = 20261210
ROOT = Path("build/async_graph_refinement")


def workloads(rng: random.Random):
    def words() -> list[int]:
        return [0, 1, 127, 128, 255, *(rng.randrange(256) for _ in range(16))]

    for index, depth in enumerate((1, 2, 3, 6)):
        yield f"linear_{index}", (
            f"fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> {{\n"
            f"  input |> buffer(depth={depth}) |> map(fn x => x - {rng.randrange(1, 64)})\n"
            f"        |> filter(fn x => x >= {rng.randrange(1, 64)})\n"
            f"        |> map(fn x => x * {rng.randrange(2, 8)})\n}}\n"
        ), {"input": words()}

    for index, depth in enumerate((1, 2, 4, 5)):
        yield f"routed_{index}", (
            f"fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> {{\n"
            f"  let (small, large) = route(input, fn x => x <= {rng.randrange(64, 192)})\n"
            f"  drop(large)\n"
            f"  small |> delay(init={rng.randrange(256)}) |> buffer(depth={depth})\n"
            f"        |> map(fn x => x ^ {rng.randrange(256)})\n}}\n"
        ), {"input": words()}

    for index, depth in enumerate((1, 2, 4, 6)):
        yield f"forked_{index}", (
            f"fn trial(input: Stream<UInt<8>>) -> Stream<(UInt<8>, UInt<8>)> {{\n"
            f"  let (a, b) = fork(input)\n"
            f"  let left = a |> buffer(depth={depth}) |> map(fn x => x | {rng.randrange(256)})\n"
            f"  let right = b |> buffer(depth={7 - depth}) |> map(fn x => x & {rng.randrange(256)})\n"
            f"  zip(left, right)\n}}\n"
        ), {"input": words()}

    for arity in (2, 3, 4, 12):
        names = [f"a{index}" for index in range(arity)]
        params = ", ".join(f"{name}: Stream<UInt<8>>" for name in names)
        fields = ", ".join("UInt<8>" for _ in names)
        args = ", ".join(names)
        yield f"joined_{arity}", (
            f"fn trial({params}) -> Stream<({fields})> {{ zip({args}) }}\n"
        ), {name: words() for name in names}

    for indices, form in enumerate((
        "scan(init=250, fn=fn (s, x) => s + x)",
        "feedback(init=17, limit=21, fn=fn (s, x) => x - s)",
        "reduce(size=3, fn=fn (s, x) => s * x)",
    )):
        yield f"stateful_{indices}", (
            f"fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> {{\n"
            f"  input |> {form} |> buffer(depth=2)\n}}\n"
        ), {"input": words()}

    for size in (1, 3):
        fields = ", ".join("UInt<8>" for _ in range(size))
        yield f"window_{size}", (
            f"fn trial(input: Stream<UInt<8>>) -> Stream<({fields})> {{\n"
            f"  input |> window(size={size})\n}}\n"
        ), {"input": words()}

    for operator in ("scan(init=250", "feedback(init=250, limit=256", "reduce(size=4"):
        name = operator.split("(")[0]
        yield f"compound_{name}", (
            "fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> {\n"
            f"  input |> {operator}, fn=fn (s, x) => ((s + x) * 3) ^ (x - s)) |> buffer(depth=2)\n}}\n"
        ), {"input": list(range(256))}

    for policy in ("Fair", "PriorityLeft", "PriorityRight"):
        yield f"fork_merge_{policy}", (
            "fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> {\n"
            "  let (a, b) = fork(input)\n"
            f"  merge(a, b, policy={policy})\n}}\n"
        ), {"input": [5, 1, 255, 0, 5]}
        yield f"independent_merge_{policy}", (
            "fn trial(a: Stream<UInt<8>>, b: Stream<UInt<8>>) -> Stream<UInt<8>> {\n"
            f"  merge(a, b, policy={policy})\n}}\n"
        ), {"a": [1, 2, 3], "b": [128, 129, 130]}

    yield "chained_merge", (
        "fn trial(a: Stream<UInt<8>>, b: Stream<UInt<8>>, c: Stream<UInt<8>>) -> Stream<UInt<8>> {\n"
        "  let ab = merge(a, b, policy=Fair)\n"
        "  merge(ab, c, policy=PriorityRight)\n}\n"
    ), {"a": [1, 2], "b": [3, 4], "c": [5, 6]}

    yield "independent_merge_tree", (
        "fn trial(a: Stream<UInt<16>>, b: Stream<UInt<16>>, c: Stream<UInt<16>>, d: Stream<UInt<16>>) -> Stream<UInt<16>> {\n"
        "  let ab = merge(a, b, policy=PriorityLeft) |> buffer(depth=2)\n"
        "  let cd = merge(c, d, policy=PriorityRight)\n"
        "  merge(ab, cd, policy=Fair)\n}\n"
    ), {name: list(range(base, base + 64)) for name, base in zip("abcd", (0, 256, 512, 768))}

    yield "counter_effect", (
        "fn trial(input: Stream<UInt<32>>, count: Counter) -> Stream<UInt<32>> {\n"
        "  input |> map_effect(fn x => count.inc(x)) |> buffer(depth=2)\n}\n"
    ), {"input": [2, 0, 1, 0xFFFFFFFF], "services": {"count": {"initial": 0xFFFFFFFF}}}

    yield "merged_counter", (
        "fn trial(a: Stream<UInt<32>>, b: Stream<UInt<32>>, count: Counter) -> Stream<UInt<32>> {\n"
        "  merge(a, b, policy=PriorityRight) |> map_effect(fn x => count.inc(x))\n}\n"
    ), {"a": [1, 2], "b": [9, 10], "services": {"count": {"initial": 0xFFFFFFFF}}}

    for calls in (2, 3, 33):
        increments = " |> map_effect(fn x => count.inc(x))" * calls
        yield f"chained_counter_{calls}", (
            "fn trial(input: Stream<UInt<32>>, count: Counter) -> Stream<UInt<32>> {\n"
            f"  input{increments}\n}}\n"
        ), {"input": [0xFFFFFFFF, 3, 5], "services": {"count": {"initial": 17}}}

    yield "boolean_map", (
        "fn trial(input: Stream<UInt<8>>) -> Stream<Bool> {\n"
        "  input |> map(fn x => x) |> map(fn x => x >= 128) |> buffer(depth=2)\n}\n"
    ), {"input": words()}

    yield "compound_unsigned_map", (
        "fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> {\n"
        "  input |> map(fn x => ((3 - x) * (x + 9)) ^ ((x & 193) | 18))\n"
        "        |> buffer(depth=2) |> map(fn x => x * x + 1)\n}\n"
    ), {"input": list(range(256))}

    yield "named_scalar_maps", (
        "fn adjust(word: UInt<8>) -> UInt<8> pure { (word * 3 + 1) ^ 128 }\n"
        "fn high(word: UInt<8>) -> Bool pure { word >= 128 }\n"
        "fn trial(input: Stream<UInt<8>>) -> Stream<Bool> {\n"
        "  input |> map(adjust) |> buffer(depth=2) |> map(high)\n}\n"
    ), {"input": list(range(256))}

    yield "forwarded_scalar_scan", (
        Path("examples/clocked_stream.trama").read_text().replace("fn clocked_stream(", "fn trial(")
    ), {"input": list(range(256))}

    yield "modular_predicates", (
        "fn wraps(x: UInt<8>) -> Bool pure { x + 25 < x }\n"
        "fn selected(x: UInt<8>) -> Bool pure { (x & 3) != ((x + 4) & 1) }\n"
        "fn trial(input: Stream<UInt<8>>) -> Stream<Bool> {\n"
        "  let (yes, no) = route(input, wraps)\n"
        "  drop(no)\n"
        "  yes |> filter(selected) |> map(fn x => (x + 1) * 3 < (x ^ 128))\n}\n"
    ), {"input": list(range(256))}


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare generated RTL and Yosys netlists with TNet")
    parser.add_argument("--case", action="append", help="run this named workload (repeatable)")
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    cases = list(workloads(random.Random(SEED)))
    if args.case:
        missing = set(args.case) - {name for name, _, _ in cases}
        if missing:
            parser.error(f"unknown cases: {', '.join(sorted(missing))}")
        cases = [case for case in cases if case[0] in args.case]
    results = []
    for name, source, fixture in cases:
        directory = args.output / name
        directory.mkdir(parents=True, exist_ok=True)
        source_path, fixture_path = directory / "trial.trama", directory / "inputs.json"
        source_path.write_text(source, encoding="utf-8")
        fixture_path.write_text(json.dumps(fixture) + "\n", encoding="utf-8")
        status = compile_trama([
            "compile", str(source_path), "--entry", "trial", "--simulate", str(fixture_path),
            "--max-steps", "5000", "--require-hdl-sim", "--require-post-synth-sim", "-o", str(directory),
        ])
        results.append({"case": name, "passed": status == 0, "artifacts": str(directory)})
    report = {"seed": SEED, "passed": all(case["passed"] for case in results), "cases": results}
    path = args.output / "report.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Async graph RTL and netlist comparison -> {path}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
