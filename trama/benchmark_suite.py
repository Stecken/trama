from __future__ import annotations

from collections import defaultdict
from typing import Any

from .activity import evaluate_activity
from .energy_model import estimate_energy
from .lower import lower_program
from .parser import parse_program
from .simulator import simulate_tnet
from .synchronous_baseline import evaluate_synchronous_baseline


def build_benchmark_suite(testcpu_graph, memory_graph=None) -> dict[str, Any]:
    memory_graph = memory_graph or testcpu_graph
    cases: dict[str, Any] = {}
    definitions = {
        "arithmetic_dense": (_arithmetic_program(64), "dense"),
        "arithmetic_sparse": (_arithmetic_program(32), "sparse"),
        "memory_burst": (_memory_program(16), "burst"),
        "control_adversarial": (_control_program(8), "dense"),
        "mixed_burst": (_mixed_program(12), "burst"),
    }
    for name, (program, schedule_kind) in definitions.items():
        graph = memory_graph if name in {"memory_burst", "mixed_burst"} else testcpu_graph
        fixture = {
            "instrs": program,
            "max_steps": max(64, len(program) * 4),
            "services": {"regs0": {"registers": {"0": 0}}, "mem0": {"memory": {}}},
        }
        simulation = simulate_tnet(graph, fixture, trace=True)
        activity = evaluate_activity(graph, simulation, "generated:benchmark_suite", "testcpu")
        energy = estimate_energy(graph, activity, "generated:benchmark_suite", "testcpu")
        baseline = evaluate_synchronous_baseline(fixture, simulation.to_dict(), "generated:benchmark_suite", "testcpu")
        instruction_count = int(baseline["instruction_count"])
        schedule = _event_schedule(instruction_count, schedule_kind)
        cases[name] = {
            "category": schedule_kind,
            "program_length": len(program),
            "committed_instructions": instruction_count,
            "reference_match": simulation.reference_match,
            "final_pc": simulation.final_pc,
            "tnet_steps": simulation.step_count,
            "tnet_steps_per_instruction": _ratio(simulation.step_count, instruction_count),
            "synchronous_cycles": baseline["cycles"],
            "synchronous_cpi": baseline["cycles_per_instruction"],
            "abstract_energy_units": energy["estimated_total_energy_units"],
            "abstract_energy_per_instruction": energy["energy_per_instruction"],
            "operator_energy_breakdown": energy["operator_energy_contributions"],
            "channel_transactions": activity["total_channel_transactions"],
            "schedule": schedule,
            "abstract_activity_per_slot": _ratio(activity["estimated_activity_score"], schedule["total_slots"]),
        }

    return {
        "schema": 1,
        "status": "passed_diagnostic" if all(case["reference_match"] for case in cases.values()) else "failed",
        "claim": "reproducible_abstract_workload_coverage_not_physical_superiority",
        "cases": cases,
        "breakdown": _aggregate_breakdown(cases),
        "sensitivity": {
            "buffer_capacity": _capacity_sensitivity(),
            "merge_contention": _contention_sensitivity(),
            "abstract_delay_scale": _delay_sensitivity(cases),
            "event_rate": _event_rate_sensitivity(cases),
        },
        "boundary_analysis": {
            "status": "diagnostic_only_no_physical_win_tie_loss_boundary",
            "favorable_hypothesis": "sparse and burst schedules reduce average event activity when idle leakage is negligible",
            "unfavorable_hypothesis": "dense control/memory workloads expose service, arbitration and storage overhead",
            "observed": "functional and abstract-event trends only",
            "physical_superiority_supported": False,
        },
        "limitations": [
            "schedules model idle slots outside the untimed TNet simulator",
            "delay scale and energy are abstract units, not seconds or joules",
            "no confidence interval is meaningful for deterministic simulation; physical repetitions remain required",
            "results must not be ranked against synchronous VCD toggles or cycles as energy/performance measurements",
        ],
    }


def _arithmetic_program(count: int) -> list[dict[str, int | str]]:
    return [{"op": "MovImm", "rd": 1, "imm": 0}] + [
        {"op": "AddImm", "rd": 1, "rs1": 1, "imm": 1} for _ in range(max(0, count - 1))
    ]


def _memory_program(groups: int) -> list[dict[str, int | str]]:
    program: list[dict[str, int | str]] = [{"op": "MovImm", "rd": 1, "imm": 0}]
    for index in range(groups):
        program.extend(
            [
                {"op": "MovImm", "rd": 2, "imm": index + 1},
                {"op": "Store", "rs": 2, "base": 1, "offset": index * 4},
                {"op": "Load", "rd": 3, "base": 1, "offset": index * 4},
            ]
        )
    return program


def _control_program(groups: int) -> list[dict[str, int | str]]:
    program: list[dict[str, int | str]] = [
        {"op": "MovImm", "rd": 1, "imm": 1},
        {"op": "MovImm", "rd": 2, "imm": 1},
    ]
    for _ in range(groups):
        branch_pc = len(program)
        program.extend(
            [
                {"op": "Beq", "rs1": 1, "rs2": 2, "target": branch_pc + 2},
                {"op": "MovImm", "rd": 3, "imm": 0xBAD},
                {"op": "AddImm", "rd": 4, "rs1": 4, "imm": 1},
            ]
        )
    return program


def _mixed_program(groups: int) -> list[dict[str, int | str]]:
    program: list[dict[str, int | str]] = [{"op": "MovImm", "rd": 1, "imm": 0}]
    for index in range(groups):
        program.extend(
            [
                {"op": "AddImm", "rd": 2, "rs1": 2, "imm": index + 1},
                {"op": "Store", "rs": 2, "base": 1, "offset": (index % 8) * 4},
                {"op": "Load", "rd": 3, "base": 1, "offset": (index % 8) * 4},
                {"op": "Xor", "rd": 4, "rs1": 2, "rs2": 3},
            ]
        )
    return program


def _event_schedule(events: int, kind: str) -> dict[str, Any]:
    if kind == "dense":
        slots = list(range(events))
    elif kind == "sparse":
        slots = [index * 8 for index in range(events)]
    else:
        slots = []
        for index in range(events):
            burst = index // 8
            within = index % 8
            slots.append(burst * 24 + within)
    total_slots = (slots[-1] + 1) if slots else 0
    return {
        "kind": kind,
        "events": events,
        "total_slots": total_slots,
        "idle_slots": total_slots - events,
        "event_rate": _ratio(events, total_slots),
    }


def _aggregate_breakdown(cases: dict[str, Any]) -> dict[str, Any]:
    totals: dict[str, float] = defaultdict(float)
    for case in cases.values():
        for operator, value in case["operator_energy_breakdown"].items():
            totals[operator] += float(value)
    total = sum(totals.values())
    return {
        "operator_energy_units": dict(sorted(totals.items())),
        "operator_percent": {name: round(100.0 * value / total, 6) if total else 0.0 for name, value in sorted(totals.items())},
        "total_operator_energy_units": total,
    }


def _capacity_sensitivity() -> list[dict[str, Any]]:
    rows = []
    values = list(range(64))
    for depth in (1, 2, 4, 8):
        source = f"fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> {{ input |> buffer(depth={depth}) |> map(fn x => x + 1) }}"
        graph = lower_program(parse_program(source), entry="pipeline")
        result = simulate_tnet(graph, {"input": values}, trace=True)
        rows.append({"capacity": depth, "steps": result.step_count, "outputs": len(result.outputs["output"]), "quiesced": result.quiesced})
    return rows


def _contention_sensitivity() -> list[dict[str, Any]]:
    source = "fn pipeline(left: Stream<UInt<32>>, right: Stream<UInt<32>>) -> Stream<UInt<32>> { merge(left, right, policy = Fair) }"
    graph = lower_program(parse_program(source), entry="pipeline")
    rows = []
    for right_count in (0, 16, 32, 48, 64):
        result = simulate_tnet(graph, {"left": list(range(64)), "right": list(range(1000, 1000 + right_count))}, trace=True)
        rows.append({"left_tokens": 64, "right_tokens": right_count, "contention_ratio": _ratio(right_count, 64 + right_count), "steps": result.step_count, "outputs": len(result.outputs["output"]), "quiesced": result.quiesced})
    return rows


def _delay_sensitivity(cases: dict[str, Any]) -> list[dict[str, Any]]:
    average_steps = sum(float(case["tnet_steps_per_instruction"] or 0) for case in cases.values()) / len(cases)
    return [
        {"delay_scale": scale, "projected_abstract_latency_per_instruction": average_steps * scale, "kind": "linear_diagnostic_projection"}
        for scale in (0.5, 1.0, 2.0, 4.0)
    ]


def _event_rate_sensitivity(cases: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "case": name,
            "event_rate": case["schedule"]["event_rate"],
            "abstract_activity_per_slot": case["abstract_activity_per_slot"],
            "abstract_energy_per_instruction": case["abstract_energy_per_instruction"],
        }
        for name, case in sorted(cases.items())
    ]


def _ratio(numerator: float | int, denominator: float | int) -> float | None:
    return float(numerator) / float(denominator) if denominator else None
