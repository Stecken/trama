from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from .model import Graph
from .simulator import simulate_tnet
from .testcpu_layout import pack_testcpu_instruction, unpack_testcpu_instruction
from .testcpu_reference import execute_testcpu_fixture_state


FUZZ_OPS = ("MovImm", "Add", "AddImm", "Sub", "And", "Or", "Xor")


def fuzz_testcpu(graph: Graph, seed: int = 1, cases: int = 100, max_instructions: int = 24) -> dict[str, Any]:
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

    mutations = _mutation_witnesses()
    return {
        "status": "passed" if not failures and all(item["detected"] for item in mutations) else "failed",
        "seed": seed,
        "cases": cases,
        "max_instructions": max_instructions,
        "instruction_total": instruction_total,
        "opcode_histogram": dict(sorted(histogram.items())),
        "covered_opcodes": sorted(histogram),
        "failures": failures,
        "semantic_mutations": mutations,
        "mutations_detected": sum(bool(item["detected"]) for item in mutations),
        "mutations_total": len(mutations),
        "scope": "TestCPU arithmetic programs; random graph topology, memory, and control-flow fuzzing remain pending",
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
