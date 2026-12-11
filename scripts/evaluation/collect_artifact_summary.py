#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def collect_summary(build_dir: Path = Path("build")) -> dict[str, Any]:
    simulation_path = build_dir / "testcpu" / "simulation.json"
    energy_path = build_dir / "testcpu_energy" / "energy.json"
    baseline_path = build_dir / "testcpu_baseline" / "sync_baseline.json"
    baseline_stats_path = build_dir / "testcpu_baseline" / "sync_baseline_stats.json"
    baseline_fpga_path = build_dir / "testcpu_baseline" / "sync_baseline_fpga_report.json"
    baseline_fpga_log = baseline_fpga_path.with_name("sync_baseline_fpga_equivalence.log")
    baseline_fpga_vcd = baseline_fpga_path.with_name("sync_baseline_fpga_equivalence.vcd")
    program_fpga_path = build_dir / "testcpu_program_fpga" / "fit.json"
    program_ecp5_path = build_dir / "testcpu_program_ecp5" / "route.json"
    program_ecp5_log = program_ecp5_path.with_name("gate_equivalence.log")
    equivalence_path = build_dir / "testcpu_hdl" / "equivalence.json"
    synthesis_path = build_dir / "testcpu_synth" / "asic" / "reports" / "synthesis.json"
    formal_path = build_dir / "testcpu_formal" / "formal.json"
    graph_invariants_path = build_dir / "testcpu" / "graph_invariants.json"
    comparison_path = build_dir / "testcpu_comparison.json"
    fuzz_path = build_dir / "testcpu_fuzz.json"
    traceability_path = build_dir / "testcpu" / "traceability.json"
    refinement_path = build_dir / "source_tnet_refinement.json"
    rtl_result_path = build_dir / "testcpu" / "testcpu_request_result.json"
    rtl_refinement_path = build_dir / "tnet_rtl_refinement.json"
    tnet_commit_proof_path = build_dir / "testcpu_tnet_commit_proof.json"
    alu_formal_pass_path = build_dir / "testcpu_alu_formal" / "PASS"
    step_formal_pass_path = build_dir / "testcpu_step_formal" / "PASS"
    arch_state_formal_pass_path = build_dir / "testcpu_arch_state_formal" / "PASS"
    memory_formal_pass_path = build_dir / "testcpu_memory_formal" / "PASS"
    control_formal_pass_path = build_dir / "testcpu_control_formal" / "PASS"
    branch_program_path = build_dir / "testcpu_branch" / "testcpu_program_result.json"
    flush_program_path = build_dir / "testcpu_flush" / "testcpu_program_result.json"
    program_synth_path = build_dir / "testcpu_branch" / "testcpu_program_synth_stats.json"
    async_progress_pass_path = build_dir / "async_progress_formal" / "PASS"
    bundled_data_pass_path = build_dir / "bundled_data_formal" / "PASS"
    reset_recovery_path = build_dir / "testcpu" / "reset_recovery.json"
    async_constraints_path = build_dir / "testcpu_synth" / "asic" / "constraints" / "async_constraints.json"
    scoped_formal_path = build_dir / "scoped_formal_completeness.json"
    lowering_certificates_path = build_dir / "lowering_certificates.json"
    benchmark_suite_path = build_dir / "benchmark_suite.json"

    simulation = read_json(simulation_path) or {}
    energy = read_json(energy_path) or {}
    baseline = read_json(baseline_path) or {}
    baseline_stats = read_json(baseline_stats_path) or {}
    baseline_fpga = read_json(baseline_fpga_path) or {}
    program_fpga = read_json(program_fpga_path) or {}
    program_ecp5 = read_json(program_ecp5_path) or {}
    ecp5_netlist = read_json(program_ecp5_path.with_name("core.json")) or {}
    ecp5_cells = ecp5_netlist.get("modules", {}).get("testcpu_program_core", {}).get("cells", {})
    ecp5_ram_names = [name for name, cell in ecp5_cells.items() if cell.get("type") == "TRELLIS_DPR16X4"]
    ecp5_instruction_ram = sum(name.startswith("imem.") for name in ecp5_ram_names)
    ecp5_data_ram = sum(name.startswith("state.memory.words.") for name in ecp5_ram_names)
    baseline_fpga_equivalent = (
        baseline_fpga_vcd.is_file() and baseline_fpga_vcd.stat().st_size > 0
        and baseline_fpga_log.is_file()
        and any(line.startswith("SYNC_BASELINE_FPGA_EQUIVALENCE_PASS ")
                for line in baseline_fpga_log.read_text(encoding="utf-8").splitlines())
    )
    equivalence = read_json(equivalence_path) or {}
    synthesis = read_json(synthesis_path) or {}
    formal = read_json(formal_path) or {}
    graph_invariants = read_json(graph_invariants_path) or {}
    comparison = read_json(comparison_path) or {}
    fuzz = read_json(fuzz_path) or {}
    traceability = read_json(traceability_path) or {}
    refinement = read_json(refinement_path) or {}
    rtl_result = read_json(rtl_result_path) or {}
    rtl_refinement = read_json(rtl_refinement_path) or {}
    tnet_commit_proof = read_json(tnet_commit_proof_path) or {}
    branch_program = read_json(branch_program_path) or {}
    flush_program = read_json(flush_program_path) or {}
    program_synth = read_json(program_synth_path) or {}
    program_synth_design = program_synth.get("design") or {}
    scoped_formal = read_json(scoped_formal_path) or {}
    lowering_certificates = read_json(lowering_certificates_path) or {}
    benchmark_suite = read_json(benchmark_suite_path) or {}
    reset_recovery = read_json(reset_recovery_path) or {}
    async_constraints = read_json(async_constraints_path) or {}
    graph_invariant_summary = graph_invariants.get("summary") or {}
    formal_coverage = formal.get("formal_coverage") or {}
    formal_completeness = formal.get("formal_completeness") or {}
    tool_results = formal.get("tool_results") or []
    local_sby_results = [
        {
            "sby_file": Path(str(item.get("sby_file", ""))).name,
            "status": item.get("status"),
        }
        for item in tool_results
        if Path(str(item.get("sby_file", ""))).name != "trama_formal.sby"
    ]

    return {
        "artifact": "TRAMA TestCPU",
        "simulation": {
            "path": str(simulation_path),
            "exists": simulation_path.exists(),
            "reference_match": simulation.get("reference_match"),
            "final_registers": simulation.get("final_register_state", {}).get("regs0"),
            "reference_registers": simulation.get("reference_final_register_state", {}).get("regs0"),
            "instruction_count": len(simulation.get("instruction_trace") or []),
            "writeback_count": len(simulation.get("writeback_trace") or []),
        },
        "energy": {
            "path": str(energy_path),
            "exists": energy_path.exists(),
            "estimated_total_energy_units": energy.get("estimated_total_energy_units"),
            "energy_per_instruction": energy.get("energy_per_instruction"),
            "regfile_read_energy_units": energy.get("regfile_read_energy_units"),
            "regfile_write_energy_units": energy.get("regfile_write_energy_units"),
            "commit_energy_units": energy.get("commit_energy_units"),
        },
        "synchronous_baseline": {
            "path": str(baseline_path),
            "exists": baseline_path.exists(),
            "kind": baseline.get("kind"),
            "cycles": baseline.get("cycles"),
            "cycles_per_instruction": baseline.get("cycles_per_instruction"),
            "async_state_match": baseline.get("async_state_match"),
            "synthesis_cells": baseline_stats.get("cells"),
            "synthesis_wire_bits": baseline_stats.get("wire_bits"),
            "vcd_exists": (build_dir / "testcpu_baseline" / "sync_baseline.vcd").exists(),
            "fpga_report_exists": baseline_fpga_path.exists(),
            "fpga_logic_cells_used": ((baseline_fpga.get("utilization") or {}).get("ICESTORM_LC") or {}).get("used"),
            "fpga_logic_cells_available": ((baseline_fpga.get("utilization") or {}).get("ICESTORM_LC") or {}).get("available"),
            "fpga_fmax_mhz": next((item.get("achieved") for item in (baseline_fpga.get("fmax") or {}).values()), None),
            "fpga_functional_equivalence": "passed" if baseline_fpga_equivalent else "missing_or_failed",
        },
        "hdl_equivalence": {
            "path": str(equivalence_path),
            "exists": equivalence_path.exists(),
            "status": equivalence.get("status"),
            "match": equivalence.get("match"),
        },
        "synthesis": {
            "path": str(synthesis_path),
            "exists": synthesis_path.exists(),
            "status": synthesis.get("status"),
            "selected_tool": synthesis.get("selected_tool"),
        },
        "formal": {
            "path": str(formal_path),
            "exists": formal_path.exists(),
            "status": formal.get("status"),
            "failed_assertions_count": len(formal.get("failed_assertions") or []),
            "checked_ratio": formal_coverage.get("checked_ratio"),
            "required_checked_ratio": formal_coverage.get("required_checked_ratio"),
            "service_checked_ratio": formal_coverage.get("service_checked_ratio"),
            "architectural_state_checked_ratio": formal_coverage.get("architectural_state_checked_ratio"),
            "commit_checked_ratio": formal_coverage.get("commit_checked_ratio"),
            "pipeline_checked_ratio": formal_coverage.get("pipeline_checked_ratio"),
            "effect_checked_ratio": formal_coverage.get("effect_checked_ratio"),
            "formal_completeness_status": formal_completeness.get("status"),
            "formal_completeness_claim": formal_completeness.get("claim"),
            "local_sby_results": local_sby_results,
            "all_runnable_local_sby_passed": bool(local_sby_results)
            and all(item.get("status") == "passed" for item in local_sby_results),
            "scoped_completeness_status": scoped_formal.get("status"),
            "scoped_completeness_claim": scoped_formal.get("claim"),
        },
        "graph_invariants": {
            "path": str(graph_invariants_path),
            "exists": graph_invariants_path.exists(),
            "status": graph_invariants.get("status"),
            "total_checks": graph_invariant_summary.get("total"),
            "passed_checks": graph_invariant_summary.get("passed"),
            "failed_checks": graph_invariant_summary.get("failed"),
        },
        "comparison": {
            "path": str(comparison_path),
            "exists": comparison_path.exists(),
            "status": comparison.get("status"),
            "functional_valid": (comparison.get("metric_validity") or {}).get("functional"),
            "area_valid": (comparison.get("metric_validity") or {}).get("area"),
            "energy_valid": (comparison.get("metric_validity") or {}).get("energy"),
            "better_than_current_methods_supported": (comparison.get("claim") or {}).get("better_than_current_methods_supported"),
            "benchmark_status": benchmark_suite.get("status"),
            "benchmark_cases": len(benchmark_suite.get("cases") or {}),
            "physical_boundary_status": (benchmark_suite.get("boundary_analysis") or {}).get("status"),
        },
        "fuzzing": {
            "path": str(fuzz_path),
            "exists": fuzz_path.exists(),
            "status": fuzz.get("status"),
            "seed": fuzz.get("seed"),
            "cases": fuzz.get("cases"),
            "instruction_total": fuzz.get("instruction_total"),
            "memory_cases": fuzz.get("memory_cases"),
            "control_cases": fuzz.get("control_cases"),
            "graph_cases": fuzz.get("graph_cases"),
            "mutations_detected": fuzz.get("mutations_detected"),
            "mutations_total": fuzz.get("mutations_total"),
        },
        "traceability": {
            "path": str(traceability_path),
            "exists": traceability_path.exists(),
            "status": traceability.get("status"),
            "total": (traceability.get("summary") or {}).get("total"),
            "aligned": (traceability.get("summary") or {}).get("aligned"),
            "misaligned": (traceability.get("summary") or {}).get("misaligned"),
        },
        "source_tnet_refinement": {
            "path": str(refinement_path),
            "exists": refinement_path.exists(),
            "status": refinement.get("status"),
            "claim": refinement.get("claim"),
            "seed": refinement.get("seed"),
            "cases": refinement.get("cases"),
            "failures": len(refinement.get("failures") or []),
            "certificate_status": lowering_certificates.get("status"),
            "certificate_count": len(lowering_certificates.get("certificates") or {}),
        },
        "tnet_rtl_refinement": {
            "path": str(rtl_refinement_path),
            "exists": rtl_refinement_path.exists(),
            "status": rtl_refinement.get("status"),
            "claim": rtl_refinement.get("claim"),
            "obligations": rtl_refinement.get("obligations", {}),
            "rtl_status": rtl_result.get("status"),
            "rtl_checks": rtl_result.get("checks", {}),
            "alu_formal_pass": alu_formal_pass_path.exists(),
            "instruction_step_formal_pass": step_formal_pass_path.exists(),
            "architectural_state_formal_pass": arch_state_formal_pass_path.exists(),
            "memory_formal_pass": memory_formal_pass_path.exists(),
            "control_formal_pass": control_formal_pass_path.exists(),
            "program_core_refinement": rtl_refinement.get("program_core_refinement", {}),
            "pipeline_rtl_refinement": rtl_refinement.get("pipeline_rtl_refinement", {}),
            "branch_program_rtl_status": branch_program.get("status"),
            "flush_program_rtl_status": flush_program.get("status"),
            "program_synthesis_cells": program_synth_design.get("num_cells"),
            "program_synthesis_wire_bits": program_synth_design.get("num_wire_bits"),
            "async_progress_formal_pass": async_progress_pass_path.exists(),
            "bundled_data_formal_pass": bundled_data_pass_path.exists(),
        },
        "tnet_commit_proof": tnet_commit_proof,
        "physical_contracts": {
            "program_fpga_fit": program_fpga,
            "program_ecp5": {
                "timing_mhz": program_ecp5.get("fmax", {}),
                "utilization": program_ecp5.get("utilization", {}),
                "distributed_ram_by_memory": {
                    "instruction_memory": ecp5_instruction_ram,
                    "data_memory": ecp5_data_ram,
                    "unattributed": len(ecp5_ram_names) - ecp5_instruction_ram - ecp5_data_ram,
                } if ecp5_cells else {},
                "mapped_equivalence_passed": program_ecp5_log.is_file() and any(
                    line.startswith("TESTCPU_ECP5_GATE_EQUIVALENCE_PASS ")
                    for line in program_ecp5_log.read_text(encoding="utf-8").splitlines()
                ),
            },
            "bundled_data_formal_pass": bundled_data_pass_path.exists(),
            "reset_recovery_status": reset_recovery.get("status"),
            "reset_recovery_claim": reset_recovery.get("claim"),
            "async_constraints_status": async_constraints.get("status"),
            "post_route_verified": async_constraints.get("post_route_verified"),
            "channel_count": len(async_constraints.get("channels") or []),
        },
        "artifact_paths": {
            "simulation_json": str(simulation_path),
            "testcpu_report": str(build_dir / "testcpu" / "report.txt"),
            "properties_sv": str(build_dir / "testcpu" / "properties.sv"),
            "graph_invariants_json": str(graph_invariants_path),
            "graph_invariants_md": str(build_dir / "testcpu" / "graph_invariants.md"),
            "activity_json": str(build_dir / "testcpu_energy" / "activity.json"),
            "energy_json": str(energy_path),
            "sync_baseline_json": str(baseline_path),
            "sync_baseline_stats_json": str(baseline_stats_path),
            "sync_baseline_vcd": str(build_dir / "testcpu_baseline" / "sync_baseline.vcd"),
            "sync_baseline_fpga_report": str(baseline_fpga_path),
            "sync_baseline_fpga_bitstream": str(build_dir / "testcpu_baseline" / "sync_baseline_fpga.bin"),
            "sync_baseline_fpga_equivalence_vcd": str(baseline_fpga_vcd),
            "testcpu_program_fpga_fit": str(program_fpga_path),
            "testcpu_program_ecp5_route": str(program_ecp5_path),
            "testcpu_program_ecp5_equivalence_vcd": str(program_ecp5_path.with_name("gate_equivalence.vcd")),
            "testcpu_request_vcd": str(build_dir / "testcpu" / "testcpu_request.vcd"),
            "testcpu_request_tb": str(build_dir / "testcpu" / "testcpu_request_tb.sv"),
            "testcpu_request_result_json": str(rtl_result_path),
            "equivalence_json": str(equivalence_path),
            "synthesis_json": str(synthesis_path),
            "formal_json": str(formal_path),
            "comparison_json": str(comparison_path),
            "comparison_markdown": str(build_dir / "testcpu_comparison.md"),
            "fuzz_json": str(fuzz_path),
            "traceability_json": str(traceability_path),
            "reproduction_manifest_json": str(build_dir / "reproduction_manifest.json"),
            "source_tnet_refinement_json": str(refinement_path),
            "tnet_rtl_refinement_json": str(rtl_refinement_path),
            "testcpu_tnet_commit_proof_json": str(tnet_commit_proof_path),
            "testcpu_alu_formal_pass": str(alu_formal_pass_path),
            "testcpu_step_formal_pass": str(step_formal_pass_path),
            "testcpu_arch_state_formal_pass": str(arch_state_formal_pass_path),
            "testcpu_memory_formal_pass": str(memory_formal_pass_path),
            "testcpu_control_formal_pass": str(control_formal_pass_path),
            "testcpu_branch_program_result": str(branch_program_path),
            "testcpu_flush_program_result": str(flush_program_path),
            "testcpu_program_synth_stats": str(program_synth_path),
            "async_progress_formal_pass": str(async_progress_pass_path),
            "bundled_data_formal_pass": str(bundled_data_pass_path),
            "reset_recovery_json": str(reset_recovery_path),
            "async_constraints_json": str(async_constraints_path),
            "scoped_formal_completeness": str(scoped_formal_path),
            "lowering_certificates_json": str(lowering_certificates_path),
            "benchmark_suite_json": str(benchmark_suite_path),
        },
    }


def render_markdown(summary: dict[str, Any]) -> str:
    simulation = summary["simulation"]
    energy = summary["energy"]
    baseline = summary["synchronous_baseline"]
    hdl = summary["hdl_equivalence"]
    synthesis = summary["synthesis"]
    formal = summary["formal"]
    graph_invariants = summary["graph_invariants"]
    comparison = summary["comparison"]
    fuzz = summary["fuzzing"]
    traceability = summary["traceability"]
    refinement = summary["source_tnet_refinement"]
    rtl_refinement = summary["tnet_rtl_refinement"]
    program_proof = rtl_refinement["program_core_refinement"]
    pipeline_comparison = rtl_refinement["pipeline_rtl_refinement"]
    tnet_commit_proof = summary.get("tnet_commit_proof", {})
    physical = summary["physical_contracts"]
    program_fit = physical.get("program_fpga_fit", {})
    program_fpga_cells = program_fit.get("utilization", {}).get("ICESTORM_LC", {})
    program_ecp5 = physical.get("program_ecp5", {})
    ecp5_ram = program_ecp5.get("utilization", {}).get("TRELLIS_RAMW", {}).get("used")
    lines = [
        "# TRAMA TestCPU Artifact Summary",
        "",
        f"- reference match: `{simulation.get('reference_match')}`",
        f"- instruction count: `{simulation.get('instruction_count')}`",
        f"- final registers: `{simulation.get('final_registers')}`",
        f"- reference registers: `{simulation.get('reference_registers')}`",
        f"- total energy: `{energy.get('estimated_total_energy_units')}` abstract units",
        f"- energy per instruction: `{energy.get('energy_per_instruction')}` abstract units",
        f"- synchronous baseline cycles: `{baseline.get('cycles')}`",
        f"- synchronous baseline CPI: `{baseline.get('cycles_per_instruction')}`",
        f"- synchronous baseline/async state match: `{baseline.get('async_state_match')}`",
        f"- synchronous baseline synthesis cells: `{baseline.get('synthesis_cells')}`",
        f"- synchronous baseline VCD available: `{baseline.get('vcd_exists')}`",
        f"- synchronous FPGA place/route: `{baseline.get('fpga_report_exists')}`",
        f"- synchronous FPGA logic cells: `{baseline.get('fpga_logic_cells_used')}/{baseline.get('fpga_logic_cells_available')}`",
        f"- synchronous FPGA achieved fmax: `{baseline.get('fpga_fmax_mhz')}` MHz",
        f"- synchronous FPGA mapped/routed functional equivalence: `{baseline.get('fpga_functional_equivalence')}`",
        f"- programmable FPGA fit: `{program_fit.get('status')}` ({program_fpga_cells.get('used')}/{program_fpga_cells.get('available')} logic cells)",
        f"- programmable ECP5 mapped equivalence: `{program_ecp5.get('mapped_equivalence_passed')}` ({ecp5_ram} distributed RAM cells)",
        f"- HDL equivalence status: `{hdl.get('status')}`",
        f"- HDL equivalence match: `{hdl.get('match')}`",
        f"- synthesis status: `{synthesis.get('status')}`",
        f"- formal status: `{formal.get('status')}`",
        f"- failed assertions: `{formal.get('failed_assertions_count')}`",
        f"- checked ratio: `{formal.get('checked_ratio')}`",
        f"- required checked ratio: `{formal.get('required_checked_ratio')}`",
        f"- service checked ratio: `{formal.get('service_checked_ratio')}`",
        f"- architectural state checked ratio: `{formal.get('architectural_state_checked_ratio')}`",
        f"- commit checked ratio: `{formal.get('commit_checked_ratio')}`",
        f"- pipeline checked ratio: `{formal.get('pipeline_checked_ratio')}`",
        f"- effect checked ratio: `{formal.get('effect_checked_ratio')}`",
        f"- formal completeness: `{formal.get('formal_completeness_status')}`",
        f"- formal proof claim: `{formal.get('formal_completeness_claim')}`",
        f"- all runnable local sby checks passed: `{formal.get('all_runnable_local_sby_passed')}`",
        f"- scoped RTL formal completeness: `{formal.get('scoped_completeness_status')}`",
        f"- graph invariant status: `{graph_invariants.get('status')}`",
        f"- graph invariant checks: `{graph_invariants.get('passed_checks')}/{graph_invariants.get('total_checks')}` passed",
        f"- physical comparison status: `{comparison.get('status')}`",
        f"- functional comparison valid: `{comparison.get('functional_valid')}`",
        f"- better-than-current-methods supported: `{comparison.get('better_than_current_methods_supported')}`",
        f"- benchmark suite: `{comparison.get('benchmark_status')}` ({comparison.get('benchmark_cases')} cases)",
        f"- differential fuzzing: `{fuzz.get('status')}` ({fuzz.get('cases')} cases, seed `{fuzz.get('seed')}`)",
        f"- semantic mutations detected: `{fuzz.get('mutations_detected')}/{fuzz.get('mutations_total')}`",
        f"- obligation traceability: `{traceability.get('status')}` ({traceability.get('aligned')}/{traceability.get('total')} aligned)",
        f"- source/TNet differential refinement: `{refinement.get('status')}` ({refinement.get('cases')} cases, seed `{refinement.get('seed')}`)",
        f"- source/TNet structural certificates: `{refinement.get('certificate_status')}` ({refinement.get('certificate_count')} rulesets)",
        f"- TNet/request-edge RTL refinement: `{rtl_refinement.get('status')}`",
        f"- arithmetic RTL formal proof: `{rtl_refinement.get('alu_formal_pass')}`",
        f"- instruction-step RTL formal proof: `{rtl_refinement.get('instruction_step_formal_pass')}`",
        f"- architectural RegFile induction proof: `{rtl_refinement.get('architectural_state_formal_pass')}`",
        f"- architectural memory induction proof: `{rtl_refinement.get('memory_formal_pass')}`",
        f"- control/flush formal proof: `{rtl_refinement.get('control_formal_pass')}`",
        f"- mixed-program RTL refinement and reachability: `{program_proof.get('status')}`",
        f"- TNet/RTL retirement and prefetch cancellation: `{pipeline_comparison.get('status')}` ({len(pipeline_comparison.get('cases', {}))} fixtures)",
        f"- TNet commit and cancellation induction: `{tnet_commit_proof.get('status')}` ({tnet_commit_proof.get('inductive_states_checked')} abstract states)",
        f"- program-driven branch RTL: `{rtl_refinement.get('branch_program_rtl_status')}`",
        f"- program-driven flush RTL: `{rtl_refinement.get('flush_program_rtl_status')}`",
        f"- program-driven generic synthesis cells: `{rtl_refinement.get('program_synthesis_cells')}`",
        f"- bounded async progress/fairness proof: `{rtl_refinement.get('async_progress_formal_pass')}`",
        f"- bundled-data component proof: `{physical.get('bundled_data_formal_pass')}`",
        f"- reset/recovery RTL: `{physical.get('reset_recovery_status')}`",
        f"- asynchronous constraint audit: `{physical.get('async_constraints_status')}`",
        f"- post-route timing verified: `{physical.get('post_route_verified')}`",
        "",
        "## Artifact Paths",
        "",
    ]
    for name, path in summary["artifact_paths"].items():
        lines.append(f"- `{name}`: `{path}`")
    lines.append("")
    return "\n".join(lines)


def write_summary(summary: dict[str, Any], build_dir: Path = Path("build")) -> tuple[Path, Path]:
    build_dir.mkdir(parents=True, exist_ok=True)
    json_path = build_dir / "artifact_summary.json"
    md_path = build_dir / "artifact_summary.md"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(summary), encoding="utf-8")
    return json_path, md_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect TRAMA TestCPU artifact results")
    parser.add_argument("--build-dir", default="build", help="Build directory to inspect")
    args = parser.parse_args()
    build_dir = Path(args.build_dir)
    summary = collect_summary(build_dir)
    json_path, md_path = write_summary(summary, build_dir)
    print(f"artifact summary JSON: {json_path}")
    print(f"artifact summary Markdown: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
