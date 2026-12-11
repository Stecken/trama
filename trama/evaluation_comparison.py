from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .activity import parse_vcd_activity


def matched_programmable_results(build_dir: Path) -> dict[str, Any]:
    fpga = _read_json(build_dir / "program_pair_ecp5/report.json")
    seeds = _read_json(build_dir / "program_pair_ecp5/seed_sweep.json")
    physical = _read_json(build_dir / "openroad/evidence.json")
    pair = physical.get("matched_program_pair", {})
    names = ("request", "baseline")
    layouts = {n: physical.get("layouts", {}).get(f"program_{n}", {}) for n in names}
    routed = all(row.get("platform") == "nangate45" and row.get("status") == "routed" for row in layouts.values())
    sim = pair.get("routed_simulation", {})
    profiles = {}
    if routed and sim.get("passed") is True:
        for profile, sample in pair.get("power", {}).items():
            request, baseline = (sample.get(name, {}) for name in names)
            if not all(r.get("status") == "estimated" and r.get("energy_pj_per_instruction", 0) > 0
                       for r in (request, baseline)):
                continue
            workload = sim.get("profiles", {}).get(profile, {})
            retired = workload.get("retirements", 0)
            elapsed = workload.get("cycles", 0) * workload.get("period_ns", 0)
            if retired > 0 and elapsed > 0 and all(r.get("instructions") == retired and r.get("elapsed_ns") == elapsed
                                                    for r in (request, baseline)):
                profiles[profile] = {"energy_ratio_request_over_baseline":
                                     request["energy_pj_per_instruction"] / baseline["energy_pj_per_instruction"],
                                     "retirements": retired, "elapsed_ns": elapsed}
    latency = pair.get("retirement_latency", {})
    latency_profiles = {}
    if routed and latency.get("passed") is True and latency.get("fixture") == "testcpu_latency.inputs.json":
        for profile, run in latency.get("profiles", {}).items():
            samples = run.get("retirement_latency_ns", {}).get("intervals", [])
            if len(samples) == run.get("retirements") == 260 and all(x > 0 for x in samples) and (
                sum(samples) == run.get("cycles", 0) * run.get("period_ns", 0)
            ):
                ordered = sorted(samples)
                latency_profiles[profile] = {
                    "retirements": len(samples), "p50_ns": ordered[math.ceil(len(samples) * .50) - 1],
                    "p99_ns": ordered[math.ceil(len(samples) * .99) - 1], "max_ns": ordered[-1],
                }
    return {
        "fpga_device": fpga.get("device"), "fpga_mapped_workload_passed": fpga.get("passed") is True,
        "fpga_seed_range_mhz": {n: [s["min_mhz"], s["max_mhz"]] for n, s in seeds.items()},
        "nangate45_both_routed": routed, "nangate45_mapped_workload_passed": sim.get("passed") is True,
        "standard_cell_area_um2": {n: row.get("standard_cell_area_um2") for n, row in layouts.items()},
        "profiles": profiles,
        "retirement_latency": latency_profiles,
        "power_method": "Nangate45 typical Liberty, extracted SPEF and workload VCD",
    }


def build_testcpu_comparison(build_dir: Path) -> dict[str, Any]:
    simulation = _read_json(build_dir / "testcpu" / "simulation.json")
    activity = _read_json(build_dir / "testcpu_energy" / "activity.json")
    energy = _read_json(build_dir / "testcpu_energy" / "energy.json")
    baseline = _read_json(build_dir / "testcpu_baseline" / "sync_baseline.json")
    baseline_stats = _read_json(build_dir / "testcpu_baseline" / "sync_baseline_stats.json")
    async_synthesis = _read_json(build_dir / "testcpu_synth" / "asic" / "reports" / "synthesis.json")
    sync_vcd = parse_vcd_activity(build_dir / "testcpu_baseline" / "sync_baseline.vcd")
    async_vcd = parse_vcd_activity(build_dir / "testcpu" / "testcpu_request.vcd")
    benchmarks = _read_json(build_dir / "benchmark_suite.json")

    async_cells = int((async_synthesis.get("area_stat_summary") or {}).get("cells") or 0)
    sync_cells = int(baseline_stats.get("cells") or 0)
    instruction_count = len(simulation.get("instruction_trace") or [])
    checks = {
        "same_workload": instruction_count > 0 and instruction_count == baseline.get("instruction_count"),
        "broad_diagnostic_workloads_pass": benchmarks.get("status") == "passed_diagnostic",
        "architectural_state_match": bool(simulation.get("reference_match")) and bool(baseline.get("async_state_match")),
        "async_rtl_has_nonzero_cells": async_cells > 0,
        "synchronous_rtl_has_nonzero_cells": sync_cells > 0,
        "same_cell_library": False,
        "both_have_physical_power_reports": False,
        "both_have_physical_timing_reports": False,
    }
    valid = {
        "functional": checks["same_workload"] and checks["architectural_state_match"],
        "area": checks["async_rtl_has_nonzero_cells"] and checks["synchronous_rtl_has_nonzero_cells"] and checks["same_cell_library"],
        "energy": checks["both_have_physical_power_reports"] and checks["same_cell_library"],
        "performance": checks["both_have_physical_timing_reports"],
    }
    return {
        "status": "sufficient" if all(valid.values()) else "inconclusive_physical_comparison",
        "workload": "TestCPU arithmetic fixture plus public abstract multi-workload diagnostic suite",
        "benchmark_suite": {
            "status": benchmarks.get("status"),
            "case_count": len(benchmarks.get("cases") or {}),
            "physical_superiority_supported": (benchmarks.get("boundary_analysis") or {}).get("physical_superiority_supported"),
        },
        "checks": checks,
        "metric_validity": valid,
        "matched_programmable": matched_programmable_results(build_dir),
        "trama": {
            "instruction_count": instruction_count,
            "abstract_tnet_steps": activity.get("total_node_firings"),
            "abstract_channel_transactions": activity.get("total_channel_transactions"),
            "abstract_energy_units": energy.get("estimated_total_energy_units"),
            "synthesis_cells": async_cells,
            "rtl_vcd_total_toggles": async_vcd.get("total_toggles"),
            "activity_kind": "abstract_event_counts",
        },
        "synchronous": {
            "instruction_count": baseline.get("instruction_count"),
            "cycles": baseline.get("cycles"),
            "cycles_per_instruction": baseline.get("cycles_per_instruction"),
            "synthesis_cells": sync_cells,
            "vcd_total_toggles": sync_vcd.get("total_toggles"),
            "activity_kind": "rtl_vcd_toggles",
        },
        "claim": {
            "functional_prototype_supported": valid["functional"],
            "better_than_current_methods_supported": all(valid.values()),
            "reason": "Generic netlist counts and abstract activity cannot establish a physical advantage. The programmable study reports its common-library results separately. A superiority claim requires all evaluation-protocol guardrails and replication.",
        },
        "non_comparable_metrics": [
            "abstract TNet energy units versus RTL VCD toggles",
            "abstract node firings versus synchronous clock cycles",
            "cell counts produced without a common technology library",
        ],
    }


def render_comparison_markdown(result: dict[str, Any]) -> str:
    lines = ["# TRAMA versus synchronous baseline", "", f"Overall status: `{result['status']}`", "", "| Generic arithmetic fixture check | Result |", "|---|---:|"]
    lines.extend(f"| {name} | `{value}` |" for name, value in result["checks"].items())
    pair = result["matched_programmable"]
    if pair["fpga_mapped_workload_passed"] or pair["nangate45_both_routed"]:
        lines.extend(["", "## Matched programmable CPUs", "",
                      f"ECP5 mapped workload passed: `{pair['fpga_mapped_workload_passed']}`. "
                      f"Nangate45 routed workload passed: `{pair['nangate45_mapped_workload_passed']}`.", ""])
        if pair["nangate45_both_routed"]:
            lines.extend(["| Implementation | Routed standard-cell area (µm²) |", "|---|---:|"])
            lines.extend(f"| {name} | {area} |" for name, area in pair["standard_cell_area_um2"].items())
        if pair["profiles"]:
            lines.extend(["", "| Profile | Retirements | Duration (ns) | Estimated energy ratio (request/synchronous) |",
                          "|---|---:|---:|---:|"])
            for profile, sample in pair["profiles"].items():
                lines.append(f"| {profile} | {sample['retirements']} | {sample['elapsed_ns']} | "
                             f"{sample['energy_ratio_request_over_baseline']:.4f} |")
        if pair["retirement_latency"]:
            lines.extend(["", "Both implementations use the same issue schedule in the 64-iteration loop.", "",
                          "| Profile | Retirements | Median interval (ns) | p99 interval (ns) | Longest interval (ns) |",
                          "|---|---:|---:|---:|---:|"])
            for profile, sample in pair["retirement_latency"].items():
                lines.append(f"| {profile} | {sample['retirements']} | {sample['p50_ns']} | "
                             f"{sample['p99_ns']} | {sample['max_ns']} |")
    lines.extend(["", "## Claim boundary", "", result["claim"]["reason"], "", f"Functional prototype supported: `{result['claim']['functional_prototype_supported']}`  ", f"Better-than-current-methods supported: `{result['claim']['better_than_current_methods_supported']}`", "", "The abstract energy score is intentionally not divided by, ranked against, or converted into the synchronous VCD toggle count.", ""])
    return "\n".join(lines)


def write_testcpu_comparison(build_dir: Path) -> tuple[Path, Path]:
    result = build_testcpu_comparison(build_dir)
    json_path = build_dir / "testcpu_comparison.json"
    markdown_path = build_dir / "testcpu_comparison.md"
    json_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(render_comparison_markdown(result), encoding="utf-8")
    return json_path, markdown_path


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
