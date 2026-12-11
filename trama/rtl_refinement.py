from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .testcpu_layout import TESTCPU_OPCODE


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _compare_pipeline_rtl(fixture_dir: Path, rtl: dict[str, Any]) -> dict[str, Any]:
    simulation_path = fixture_dir / "simulation.json"
    simulation = _read_json(simulation_path)
    pc_trace = simulation.get("pc_trace", [])
    writes = simulation.get("writeback_trace", [])
    memory_writes = simulation.get("memory_write_trace", [])
    memory_by_step = {entry["step"]: entry for entry in memory_writes}
    commits = simulation.get("commit_trace", [])
    canceled = simulation.get("pipeline_canceled_token_trace", [])
    safety = simulation.get("architectural_state_safety", {})
    commit_ids = [entry["value"].get("fetch_id") for entry in commits]
    expected_trace = []
    redirects = 0
    for pc_entry, write in zip(pc_trace, writes):
        pc = pc_entry["pc"]
        next_pc = pc_entry["next_pc"]
        opcode = TESTCPU_OPCODE[pc_entry["op"]]
        redirects = (redirects + (next_pc != pc + 1)) & 0xFFFF
        rd = write["register_id"]
        store = memory_by_step.get(write["step"])
        expected_trace.append({
            "pc": pc, "opcode": opcode, "next_pc": next_pc, "redirects": redirects,
            "register_write": {"rd": rd, "value": write["state_after"]} if 1 <= opcode <= 8 and rd else None,
            "memory_write": {"address": store["address"], "value": store["state_after"]} if store else None,
        })
    actual_trace = rtl.get("retirement_trace", [])
    first_difference = next((
        {"instruction": i, "tnet": expected, "rtl": actual}
        for i, (expected, actual) in enumerate(zip(expected_trace, actual_trace), start=1)
        if expected != actual
    ), None)
    checks = {
        "tnet_matches_reference": simulation.get("reference_match") is True and simulation.get("quiesced") is True,
        "rtl_fixture_passed": rtl.get("status") == "passed",
        "retired_instructions_match": (
            bool(pc_trace) and len(pc_trace) == len(writes) == len(commits) == len(actual_trace)
            and [write.get("seq") for write in writes] == list(range(len(pc_trace)))
            and [write.get("pc") for write in writes] == [entry["pc"] for entry in pc_trace]
            and len(memory_by_step) == len(memory_writes)
            and memory_by_step.keys() <= {entry["step"] for entry in writes}
            and first_difference is None
            and simulation.get("final_pc") == rtl.get("checks", {}).get("final_pc")
        ),
        "prefetch_canceled_before_commit": (
            bool(canceled) and None not in commit_ids
            and len(set(commit_ids)) == len(commit_ids)
            and commit_ids == [write.get("fetch_id") for write in writes]
            and all(entry["fetch_id"] not in commit_ids for entry in canceled)
            and safety.get("canceled_token_commits") == safety.get("committed_rollbacks") == 0
            and safety.get("arch_state_only_changes_after_commit") is True
        ),
    }
    return {
        "status": "passed" if all(checks.values()) else "incomplete" if not simulation or not rtl else "failed",
        "checks": checks,
        "tnet_retirements": len(expected_trace),
        "rtl_retirements": len(actual_trace),
        "canceled_prefetches": len(canceled),
        "first_retirement_difference": first_difference,
        "tnet_simulation": str(simulation_path),
        "rtl_simulation": str(fixture_dir / "testcpu_program_result.json"),
    }


def collect_tnet_rtl_refinement(
    tnet_dir: Path,
    alu_formal_dir: Path,
) -> dict[str, Any]:
    simulation_path = tnet_dir / "simulation.json"
    rtl_path = tnet_dir / "testcpu_request_result.json"
    alu_pass_path = alu_formal_dir / "PASS"
    step_pass_path = alu_formal_dir.parent / "testcpu_step_formal" / "PASS"
    arch_state_pass_path = alu_formal_dir.parent / "testcpu_arch_state_formal" / "PASS"
    memory_pass_path = alu_formal_dir.parent / "testcpu_memory_formal" / "PASS"
    control_pass_path = alu_formal_dir.parent / "testcpu_control_formal" / "PASS"
    program_pass_path = alu_formal_dir.parent / "testcpu_program_formal" / "PASS"
    program_cover_path = alu_formal_dir.parent / "testcpu_program_cover" / "PASS"
    program_trace_path = program_cover_path.parent / "engine_0" / "trace0.vcd"
    branch_rtl_path = tnet_dir.parent / "testcpu_branch" / "testcpu_program_result.json"
    flush_rtl_path = tnet_dir.parent / "testcpu_flush" / "testcpu_program_result.json"
    simulation = _read_json(simulation_path)
    rtl = _read_json(rtl_path)
    branch_rtl = _read_json(branch_rtl_path)
    flush_rtl = _read_json(flush_rtl_path)
    mixed_dir = tnet_dir.parent / "testcpu_mixed"
    pipeline_cases = {
        "branch": _compare_pipeline_rtl(branch_rtl_path.parent, branch_rtl),
        "flush": _compare_pipeline_rtl(flush_rtl_path.parent, flush_rtl),
        "mixed": _compare_pipeline_rtl(mixed_dir, _read_json(mixed_dir / "testcpu_program_result.json")),
    }
    pipeline_statuses = {case["status"] for case in pipeline_cases.values()}
    program_proof_complete = (
        program_pass_path.is_file()
        and program_cover_path.is_file()
        and program_trace_path.is_file()
        and program_trace_path.stat().st_size > 0
    )
    issue_proofs = {}
    build = alu_formal_dir.parent
    for variant in ("gated", "sync"):
        proof = build / f"testcpu_program_{variant}_prove" / "PASS"
        cover = build / f"testcpu_program_{variant}_cover"
        traces = [cover / "engine_0" / f"trace{i}.vcd" for i in range(3)]
        complete = proof.is_file() and (cover / "PASS").is_file() and all(
            trace.is_file() and trace.stat().st_size > 0 for trace in traces
        )
        issue_proofs[variant] = {
            "status": "passed" if complete else "incomplete", "proof": str(proof),
            "cover_traces": [str(trace) for trace in traces],
            "reset_contract": ("reset changes on falling source edges" if variant == "gated"
                               else "reset may change on either half-cycle boundary"),
        }
    obligations = {
        "tnet_matches_architectural_reference": simulation.get("reference_match") is True,
        "rtl_matches_fixture_observables": rtl.get("status") == "passed",
        "arithmetic_datapath_formally_proved": alu_pass_path.exists(),
        "instruction_effects_and_handshake_formally_proved": step_pass_path.exists(),
        "arithmetic_instruction_sequences_inductively_proved": arch_state_pass_path.exists(),
        "memory_transitions_inductively_proved": memory_pass_path.exists(),
        "control_and_flush_formally_proved": control_pass_path.exists(),
        "program_driven_branch_fixture_matches": branch_rtl.get("status") == "passed",
        "program_driven_flush_fixture_matches": flush_rtl.get("status") == "passed",
    }
    return {
        "schema": 1,
        "status": "passed_bounded_compositional" if all(obligations.values()) else "incomplete",
        "claim": "bounded_compositional_tnet_to_request_edge_rtl_refinement",
        "obligations": obligations,
        "rtl_checks": rtl.get("checks", {}),
        "evidence": {
            "tnet_simulation": str(simulation_path),
            "rtl_result": str(rtl_path),
            "rtl_vcd": str(tnet_dir / "testcpu_request.vcd"),
            "alu_symbiyosys_pass": str(alu_pass_path),
            "instruction_step_symbiyosys_pass": str(step_pass_path),
            "architectural_state_symbiyosys_pass": str(arch_state_pass_path),
            "memory_symbiyosys_pass": str(memory_pass_path),
            "control_symbiyosys_pass": str(control_pass_path),
            "branch_program_rtl_result": str(branch_rtl_path),
            "flush_program_rtl_result": str(flush_rtl_path),
        },
        "formal_scope": {
            "opcodes": ["MovImm", "Add", "AddImm", "Sub", "And", "Or", "Xor", "Load", "Store"],
            "quantification": "all 32-bit operands and immediates; all 4-bit opcode values",
            "sequence_proof": "k-inductive equality of all 32 registers for arbitrary arithmetic instruction sequences",
            "memory_proof": "k-inductive write/stability/read congruence for an arbitrary word across arbitrary write sequences",
            "control_proof": "all branch operands, PCs and targets for Jump, Beq, Bne and flush decisions",
        },
        "program_core_refinement": {
            "status": "passed" if program_proof_complete else "incomplete",
            "claim": "inductive_architectural_refinement_of_the_program_driven_rtl",
            "scope": "packed programs of 0 through 256 instructions, including architectural PC 256, redirect count, done, all registers and both memories",
            "proof": str(program_pass_path),
            "mixed_sequence_cover": str(program_cover_path),
            "mixed_sequence_vcd": str(program_trace_path),
            "issue_wrappers": issue_proofs,
        },
        "pipeline_rtl_refinement": {
            "status": "failed" if "failed" in pipeline_statuses else "incomplete" if "incomplete" in pipeline_statuses else "passed",
            "claim": "fixture_bounded_tnet_and_rtl_retirement_equivalence_with_tnet_prefetch_cancellation",
            "cases": pipeline_cases,
        },
        "limitations": [
            "global TNet pipeline refinement and speculative token transitions remain open",
            "the program-core proof models discrete request edges and does not establish liveness or physical delay robustness",
        ],
    }
