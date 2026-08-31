from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .activity import parse_vcd_activity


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
            "reason": "functional RTL simulation and nonzero generic synthesis are supported, but no common-library timing/power reports exist and request-edge control is not yet delay-robust",
        },
        "non_comparable_metrics": [
            "abstract TNet energy units versus RTL VCD toggles",
            "abstract node firings versus synchronous clock cycles",
            "cell counts produced without a common technology library",
        ],
    }


def render_comparison_markdown(result: dict[str, Any]) -> str:
    lines = ["# TRAMA versus synchronous baseline", "", f"Overall status: `{result['status']}`", "", "| Check | Result |", "|---|---:|"]
    lines.extend(f"| {name} | `{value}` |" for name, value in result["checks"].items())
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
