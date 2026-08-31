from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from .model import Graph
from .lower import lower_program
from .parser import parse_program
from .simulator import simulate_tnet
from .testcpu_layout import pack_testcpu_instruction, unpack_testcpu_instruction
from .testcpu_reference import execute_testcpu_fixture_state


FUZZ_OPS = ("MovImm", "Add", "AddImm", "Sub", "And", "Or", "Xor")


def fuzz_testcpu(
    graph: Graph,
    seed: int = 1,
    cases: int = 100,
    max_instructions: int = 24,
    memory_graph: Graph | None = None,
    control_graph: Graph | None = None,
    graph_cases: int = 0,
) -> dict[str, Any]:
    rng = random.Random(seed)
    failures: list[dict[str, Any]] = []
    histogram: Counter[str] = Counter()
    instruction_total = 0
    for case_index in range(cases):
        program = _random_program(rng, rng.randint(1, max_instructions))
        fixture = {"instrs": program, "services": {"regs0": {"registers": {"0": 0}}}}
        reference = execute_testcpu_fixture_state(fixture)
        simulation = simulate_tnet(graph, fixture)
        actual = simulation.final_register_state.get("regs0")
        for instruction in program:
            histogram[str(instruction["op"])] += 1
            instruction_total += 1
            if unpack_testcpu_instruction(pack_testcpu_instruction(instruction)) != instruction:
                failures.append({"case": case_index, "kind": "layout_round_trip", "instruction": instruction})
        if actual != reference["registers"]:
            failures.append({"case": case_index, "kind": "differential_state", "program": program, "expected": reference["registers"], "actual": actual})

    memory_cases = cases // 4 if memory_graph is not None else 0
    for case_index in range(memory_cases):
        fixture = _random_memory_fixture(rng)
        reference = execute_testcpu_fixture_state(fixture)
        simulation = simulate_tnet(memory_graph, fixture)
        _record_program_coverage(fixture["instrs"], histogram)
        instruction_total += len(fixture["instrs"])
        if simulation.final_register_state.get("regs0") != reference["registers"] or simulation.final_memory_state.get("mem0") != reference["memory"]:
            failures.append({"case": case_index, "kind": "memory_differential_state", "fixture": fixture})

    control_cases = cases // 4 if control_graph is not None else 0
    for case_index in range(control_cases):
        fixture = _random_control_fixture(rng)
        reference = execute_testcpu_fixture_state(fixture)
        simulation = simulate_tnet(control_graph, fixture)
        _record_program_coverage(fixture["instrs"], histogram)
        instruction_total += len(fixture["instrs"])
        if simulation.final_register_state.get("regs0") != reference["registers"] or simulation.final_pc != reference["final_pc"]:
            failures.append({"case": case_index, "kind": "control_differential_state", "fixture": fixture})

    graph_fuzz = _fuzz_linear_graphs(rng, graph_cases)
    failures.extend(graph_fuzz["failures"])

    mutations = _mutation_witnesses()
    return {
        "status": "passed" if not failures and all(item["detected"] for item in mutations) else "failed",
        "seed": seed,
        "cases": cases,
        "memory_cases": memory_cases,
        "control_cases": control_cases,
        "graph_cases": graph_cases,
        "max_instructions": max_instructions,
        "instruction_total": instruction_total,
        "opcode_histogram": dict(sorted(histogram.items())),
        "covered_opcodes": sorted(histogram),
        "failures": failures,
        "semantic_mutations": mutations,
        "mutations_detected": sum(bool(item["detected"]) for item in mutations),
        "mutations_total": len(mutations),
        "graph_stage_histogram": graph_fuzz["stage_histogram"],
        "scope": "TestCPU arithmetic, memory, bounded forward-control programs, and random acyclic map/buffer graphs",
    }


def write_fuzz_report(path: Path, result: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _random_program(rng: random.Random, length: int) -> list[dict[str, Any]]:
    program: list[dict[str, Any]] = []
    for _ in range(length):
        op = rng.choice(FUZZ_OPS)
        rd = rng.randint(0, 7)
        rs1 = rng.randint(0, 7)
        rs2 = rng.randint(0, 7)
        if op == "MovImm":
            program.append({"op": op, "rd": rd, "imm": rng.randint(-(1 << 31), (1 << 31) - 1)})
        elif op == "AddImm":
            program.append({"op": op, "rd": rd, "rs1": rs1, "imm": rng.randint(-1024, 1024)})
        else:
            program.append({"op": op, "rd": rd, "rs1": rs1, "rs2": rs2})
    return program


def _random_memory_fixture(rng: random.Random) -> dict[str, Any]:
    address = rng.randrange(0, 64) * 4
    value = rng.getrandbits(32)
    program = [
        {"op": "MovImm", "rd": 1, "imm": address},
        {"op": "MovImm", "rd": 2, "imm": value},
        {"op": "Store", "rs": 2, "base": 1, "offset": 0},
        {"op": "Load", "rd": 3, "base": 1, "offset": 0},
        {"op": "AddImm", "rd": 4, "rs1": 3, "imm": rng.randint(-32, 32)},
    ]
    return {"instrs": program, "services": {"regs0": {"registers": {"0": 0}}, "mem0": {"memory": {str(address): rng.getrandbits(32)}}}}


def _random_control_fixture(rng: random.Random) -> dict[str, Any]:
    left = rng.randint(0, 31)
    equal = bool(rng.getrandbits(1))
    right = left if equal else (left + rng.randint(1, 31)) & 0xFFFFFFFF
    branch = rng.choice(("Beq", "Bne"))
    program = [
        {"op": "MovImm", "rd": 1, "imm": left},
        {"op": "MovImm", "rd": 2, "imm": right},
        {"op": branch, "rs1": 1, "rs2": 2, "target": 4},
        {"op": "MovImm", "rd": 3, "imm": 111},
        {"op": "Jump", "target": 5},
        {"op": "Add", "rd": 4, "rs1": 1, "rs2": 2},
    ]
    return {"instrs": program, "max_steps": 16, "services": {"regs0": {"registers": {"0": 0}}}}


def _record_program_coverage(program: list[dict[str, Any]], histogram: Counter[str]) -> None:
    for instruction in program:
        histogram[str(instruction["op"])] += 1


def _fuzz_linear_graphs(rng: random.Random, cases: int) -> dict[str, Any]:
    failures: list[dict[str, Any]] = []
    stage_histogram: Counter[str] = Counter()
    for case_index in range(cases):
        additions: list[int] = []
        stages: list[str] = []
        for _ in range(rng.randint(1, 8)):
            if rng.random() < 0.65:
                amount = rng.randint(0, 31)
                additions.append(amount)
                stages.append(f"    |> map(fn x => x + {amount})")
                stage_histogram["Map"] += 1
            else:
                depth = rng.randint(1, 4)
                stages.append(f"    |> buffer(depth = {depth})")
                stage_histogram["Buffer"] += 1
        source = "fn fuzz_graph(input: Stream<UInt<32>>) -> Stream<UInt<32>> {\n  input\n" + "\n".join(stages) + "\n}\n"
        values = [rng.randint(0, 1000) for _ in range(rng.randint(1, 12))]
        try:
            graph = lower_program(parse_program(source), entry="fuzz_graph")
            simulation = simulate_tnet(graph, {"input": values})
            expected = [value + sum(additions) for value in values]
            if simulation.outputs.get("output") != expected or not simulation.quiesced:
                failures.append({"case": case_index, "kind": "random_graph_differential", "source": source, "expected": expected, "actual": simulation.outputs.get("output")})
        except Exception as exc:
            failures.append({"case": case_index, "kind": "random_graph_exception", "source": source, "error": str(exc)})
    return {"failures": failures, "stage_histogram": dict(sorted(stage_histogram.items()))}


def _mutation_witnesses() -> list[dict[str, Any]]:
    witnesses = [
        ("add_changed_to_sub", [{"op": "MovImm", "rd": 1, "imm": 9}, {"op": "MovImm", "rd": 2, "imm": 4}, {"op": "Add", "rd": 3, "rs1": 1, "rs2": 2}], 2, "Sub"),
        ("and_changed_to_or", [{"op": "MovImm", "rd": 1, "imm": 10}, {"op": "MovImm", "rd": 2, "imm": 12}, {"op": "And", "rd": 3, "rs1": 1, "rs2": 2}], 2, "Or"),
        ("xor_changed_to_or", [{"op": "MovImm", "rd": 1, "imm": 10}, {"op": "MovImm", "rd": 2, "imm": 12}, {"op": "Xor", "rd": 3, "rs1": 1, "rs2": 2}], 2, "Or"),
    ]
    results: list[dict[str, Any]] = []
    for name, program, index, replacement in witnesses:
        fixture = {"instrs": program, "services": {"regs0": {"registers": {"0": 0}}}}
        expected = execute_testcpu_fixture_state(fixture)["registers"]
        mutant = [dict(item) for item in program]
        mutant[index]["op"] = replacement
        actual = execute_testcpu_fixture_state({**fixture, "instrs": mutant})["registers"]
        results.append({"name": name, "detected": expected != actual})
    return results
