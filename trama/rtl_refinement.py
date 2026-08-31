from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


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
    branch_rtl_path = tnet_dir.parent / "testcpu_branch" / "testcpu_program_result.json"
    flush_rtl_path = tnet_dir.parent / "testcpu_flush" / "testcpu_program_result.json"
    simulation = _read_json(simulation_path)
    rtl = _read_json(rtl_path)
    branch_rtl = _read_json(branch_rtl_path)
    flush_rtl = _read_json(flush_rtl_path)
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
        "limitations": [
            "datapath, state and control components are individually proved, but arbitrary mixed-program composition is not yet a single global theorem",
            "the result does not prove arbitrary programs or delay robustness",
        ],
    }
