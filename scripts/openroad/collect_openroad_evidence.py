#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


ROOT = Path("build/openroad")
PATTERNS = ("dense", "sparse", "burst")
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
SDF_DIAGNOSTIC = r"SDF (?:error|warning)|sdf_interconnect:|Unable to match"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def read_json(path: Path) -> dict[str, Any]:
    text = read(path)
    return json.loads(text) if text else {}


def present(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def layout(root: Path, platform: str, design: str) -> dict[str, Any]:
    location = Path(platform, design, "base")
    results = root / "results" / location
    reports = root / "reports" / location
    logs = root / "logs" / location
    final = read_json(logs / "6_report.json")
    route = read_json(logs / "5_2_route.json")
    synthesis = re.search(
        rf"(?m)^Elapsed time: ([\d:]+\.\d+)\[h:\]min:sec\..*Peak memory: ({NUMBER})KB",
        read(logs / "1_2_yosys.log"),
    )
    synthesis_seconds = None
    if synthesis:
        time_parts = reversed(synthesis[1].split(":"))
        synthesis_seconds = sum(float(part) * 60**index for index, part in enumerate(time_parts))
    drc_report = reports / "6_drc.lyrdb"
    drc_categories: dict[str, int] | None = None
    if present(drc_report):
        drc_categories = {}
        for item in ElementTree.parse(drc_report).findall("./items/item/category"):
            category = item.text or "unknown"
            drc_categories[category] = drc_categories.get(category, 0) + 1
    lvs_log = read(logs / "6_lvs.log")
    lvs_report = results / "6_lvs.lvsdb"
    lvs = "missing"
    if "LVS not supported" in read(lvs_report):
        lvs = "unsupported"
    elif present(lvs_report):
        if "Congratulations! Netlists match." in lvs_log:
            lvs = "passed"
        elif re.search(r"(?mi)(?:LVS (?:failed|mismatch)|netlists (?:do not match|differ))", lvs_log):
            lvs = "failed"
        else:
            lvs = "report_available"
    prefix = "finish__design__instance__area__class:"
    return {
        "platform": platform,
        "status": "routed" if all(present(results / f"6_final.{ext}") for ext in ("gds", "v", "odb", "spef")) else "incomplete",
        "standard_cell_area_um2": final.get("finish__design__instance__area__stdcell"),
        "yosys_synthesis_elapsed_seconds": synthesis_seconds,
        "yosys_synthesis_peak_kib": float(synthesis[2]) if synthesis else None,
        "area_by_cell_class_um2": {name[len(prefix):]: value for name, value in final.items() if name.startswith(prefix)},
        "setup_slack_ns": final.get("finish__timing__setup__ws"),
        "hold_slack_ns": final.get("finish__timing__hold__ws"),
        "routing_violations": route.get("detailedroute__route__drc_errors"),
        "deck_drc_violations": sum(drc_categories.values()) if drc_categories is not None else None,
        "deck_drc_by_category": drc_categories,
        "lvs": lvs,
        "gds": str(results / "6_final.gds"),
    }


def timing_path(path: Path, *, capture_pin: str | None = None) -> dict[str, Any]:
    for check in read_json(path).get("checks", []):
        points = check.get("source_path", [])
        if capture_pin and not check["endpoint"].endswith(capture_pin):
            continue
        if points and isinstance(check.get("slack"), (int, float)):
            return {
                "startpoint": check["startpoint"], "endpoint": check["endpoint"],
                "propagation_ns": 1e9 * (points[-1]["arrival"] - points[0]["arrival"]),
                "slack_ns": 1e9 * check["slack"],
            }
    return {}


def power_rows(directory: Path) -> tuple[dict[str, Any], int]:
    text = read(directory / "power.txt")
    if "Watts" not in text:
        return {}, 0
    groups = {
        group: dict(zip(("internal_w", "switching_w", "leakage_w", "total_w"), map(float, components)))
        for group, *components in re.findall(rf"(?m)^\s*(Sequential|Combinational|Clock|Macro|Pad|Total)[ \t]+({NUMBER})[ \t]+({NUMBER})[ \t]+({NUMBER})[ \t]+({NUMBER})", text)
    }
    annotation = read(directory / "activity_annotation.txt")
    counts = re.search(r"(?mi)^\s*vcd[ \t]+(\d+)\s*$", annotation)
    if not counts:
        counts = re.search(r"(?mi)Annotated\s+(\d+)\s+pin", read(directory / "openroad_power.log"))
    return groups, int(counts[1]) if counts is not None else 0


def window_power(directory: Path) -> dict[str, Any]:
    capture = read_json(directory / "capture.json")
    if not capture:
        return {"status": "missing"}
    readings = []
    for index in range(capture["windows"]):
        groups, annotated = power_rows(directory / f"window_{index}")
        if "Total" not in groups or annotated <= 0 or groups["Total"]["total_w"] <= 0:
            return {"status": "incomplete"}
        readings.append(1e3 * groups["Total"]["total_w"])
    return {
        "status": "estimated", "window_ns": capture["duration_ns"], "window_average_power_mw": readings,
        "maximum_window_average_power_mw": max(readings),
    }


def activity_power(directory: Path, workload: dict[str, int] | None = None, vcd: Path | None = None) -> dict[str, Any]:
    if workload is None:
        simulation = re.search(r"ASIC_ISSUE_PASS retired=(\d+) cycles=(\d+) period_ns=(\d+)", read(directory / "simulation.log"))
        if simulation is None:
            return {"status": "incomplete"}
        events, cycles, period_ns = map(int, simulation.groups())
    else:
        events, cycles, period_ns = (workload[key] for key in ("retirements", "cycles", "period_ns"))
    groups, annotated = power_rows(directory)
    if "Total" not in groups or annotated <= 0:
        return {"status": "incomplete", "reason": "positive VCD annotation and a total power row are required"}
    elapsed_ns = cycles * period_ns
    if not events or not elapsed_ns or groups["Total"]["total_w"] <= 0:
        return {"status": "incomplete", "reason": "invalid power or workload duration"}
    vcd = vcd or directory / "activity_normalized.vcd"
    if not present(vcd):
        return {"status": "incomplete", "reason": "normalized VCD missing"}
    with vcd.open("rb") as capture:
        header = capture.read(1024)
        capture.seek(-min(vcd.stat().st_size, 128), 2)
        end = capture.read().splitlines()[-1]
    if not re.search(rb"\$timescale\s+1ps\s+\$end", header) or end != f"#{elapsed_ns * 1000}".encode():
        return {"status": "incomplete", "reason": "VCD time scale or duration differs from the measured workload"}
    missing = re.search(r"(?mi)^\s*unannotated\s+(\d+)\s*$", read(directory / "activity_annotation.txt"))
    return {
        "status": "estimated", "instructions": events, "elapsed_ns": elapsed_ns, "annotated_pins": annotated,
        "unannotated_pins": int(missing[1]) if missing else None,
        "throughput_per_second": events * 1e9 / elapsed_ns,
        "average_power_mw": groups["Total"]["total_w"] * 1e3,
        "energy_pj_per_instruction": groups["Total"]["total_w"] * elapsed_ns * 1e3 / events,
        "groups": groups,
        "power_windows": window_power(directory / "windows"),
    }


def period_sweep(directory: Path) -> dict[str, Any]:
    points = []
    for setup_path in directory.glob("period_*_setup.txt"):
        period = setup_path.name.split("_")[1]
        hold_path = directory / f"period_{period}_hold.txt"
        setup = re.search(rf"^worst slack max ({NUMBER})", read(setup_path))
        hold = re.search(rf"^worst slack min ({NUMBER})", read(hold_path))
        if setup and hold:
            setup_ns, hold_ns = float(setup[1]), float(hold[1])
            points.append({"period_ns": float(period), "setup_slack_ns": setup_ns, "hold_slack_ns": hold_ns})
    points.sort(key=lambda point: point["period_ns"])
    passing = [point["period_ns"] for point in points if min(point["setup_slack_ns"], point["hold_slack_ns"]) >= 0]
    return {"fixed_layout_sta": points, "shortest_passing_sample_ns": min(passing, default=None)}


def synthesis_views(area: Path, variant: str, top: str) -> dict[str, Any]:
    views = {}
    for view in ("flat", "hierarchy"):
        directory = area / f"{variant}_{view}"
        stats = read_json(directory / "stats.json")
        times = read(directory / "time.txt").split()
        if not stats or len(times) != 4:
            continue
        total = stats["design"]["area"]
        views[view] = {"mapped_area_um2": total, "elapsed_s": float(times[0]),
                       "user_cpu_s": float(times[1]), "system_cpu_s": float(times[2]), "peak_kib": int(times[3])}
        if view == "hierarchy":
            modules = {key.lstrip("\\"): val for key, val in stats["modules"].items()}
            attributed = {}

            def visit(name: str, count: int) -> None:
                module = modules[name]
                own_area = module["area"]
                for cell, copies in module["num_cells_by_type"].items():
                    if cell in modules:
                        own_area -= copies * modules[cell]["area"]
                        visit(cell, count * copies)
                attributed[name] = round(attributed.get(name, 0) + count * own_area, 6)

            visit(top, 1)
            if abs(sum(attributed.values()) - total) > 0.001 or min(attributed.values()) < 0:
                raise ValueError(f"{variant} attributed area does not sum to the mapped design")
            views[view]["exclusive_area_by_module_um2"] = attributed
            top_cells = modules[top]["num_cells_by_type"]
            views[view]["area_by_direct_child_um2"] = {
                cell: round(copies * modules[cell]["area"], 6)
                for cell, copies in top_cells.items() if cell in modules
            }
    return views


def programmable_pair(root: Path) -> dict[str, Any]:
    area = root / "program_pair_area"
    variants = {variant: synthesis_views(area, variant, "testcpu_program_pair") for variant in ("request", "baseline")}
    sim = root / "program_pair_sim"
    validation = read_json(sim / "report.json")
    power = {}
    if validation.get("passed"):
        for profile, workload in validation["profiles"].items():
            directory = sim / profile
            pair = {variant: activity_power(directory / variant, workload, directory / "activity_normalized.vcd")
                    for variant in variants}
            if all(row["status"] == "estimated" for row in pair.values()):
                pair["energy_ratio_request_over_baseline"] = pair["request"]["energy_pj_per_instruction"] / pair["baseline"]["energy_pj_per_instruction"]
            power[profile] = pair
    return {"synthesis": variants, "yosys_version": read(area / "yosys-version.txt").strip(),
            "liberty_sha256": read(area / "liberty.sha256").split(" ")[0],
            "routed_simulation": validation, "power": power,
            "retirement_latency": read_json(root / "program_pair_latency" / "report.json"),
            "period_sweep": {v: period_sweep(root / "measurements" / f"program_{v}" / "sweep") for v in variants}}


def pc_visibility(directory: Path) -> dict[str, Any]:
    """Clock port to observable PC port, including the propagated clock tree and clock-to-Q."""
    bounds = {"min": [], "max": []}
    for delay, values in bounds.items():
        for bit in range(8):
            checks = read_json(directory / f"pc_{bit}_{delay}.json").get("checks", [])
            if len(checks) != 1:
                return {"status": "incomplete", "missing": f"pc_{bit}_{delay}"}
            check = checks[0]
            clock = check.get("source_clock_path", [])
            if (not clock or clock[0]["pin"] != "clk" or check.get("source_clock") != "source"
                    or check.get("source_clock_edge") != "rise" or check.get("path_type") != delay
                    or check.get("endpoint") != f"debug_pc[{bit}]"):
                return {"status": "incomplete", "invalid_path": f"pc_{bit}_{delay}"}
            values.append((check["data_arrival_time"] - clock[0]["arrival"]) * 1e9)
    return {"status": "measured_sta", "per_bit_ns": bounds, "earliest_ns": min(bounds["min"]),
            "latest_ns": max(bounds["max"]), "scope": "rising source clock to an observable PC transition"}


def collect(root: Path) -> dict[str, Any]:
    scalar = root / "measurements" / "scalar_dataflow"
    request = root / "measurements" / "request_core"
    data, req = timing_path(scalar / "data_max.json"), timing_path(scalar / "request_min.json")
    scalar_margin = req["propagation_ns"] - data["propagation_ns"] if data and req else None
    scalar_simulation = read(scalar / "timed.log")
    components = [
        *(f"elastic_depth_{depth}" for depth in (1, 2, 4, 8)),
        "transactional_merge_0", "transactional_merge_1", "testcpu_control_area",
    ]
    power = {}
    for pattern in PATTERNS:
        pair = {name: activity_power(root / "activity" / name / pattern) for name in ("request", "baseline")}
        if all(row["status"] == "estimated" for row in pair.values()):
            request_power, baseline_power = pair["request"], pair["baseline"]
            if (request_power["instructions"], request_power["elapsed_ns"]) == (baseline_power["instructions"], baseline_power["elapsed_ns"]):
                pair["energy_ratio_request_over_baseline"] = request_power["energy_pj_per_instruction"] / baseline_power["energy_pj_per_instruction"]
        power[pattern] = pair
    return {
        "schema": 1,
        "scalar_sky130_pvt": read_json(root / "measurements/scalar_sky130_pvt/report.json"),
        "program_pc_visibility": {v: pc_visibility(root / "measurements" / f"program_{v}" / "pc_outputs")
                                  for v in ("request", "baseline")},
        "layouts": {design: layout(root, platform, design) for platform, design in (
            ("nangate45", "request_core"), ("nangate45", "scalar_dataflow"), ("sky130hd", "scalar_sky130"),
            ("sky130hd", "scalar_sky130_guardband"),
            ("nangate45", "issue_request"), ("nangate45", "issue_baseline"),
            ("nangate45", "program_request"), ("nangate45", "program_baseline"),
            *(("nangate45", f"merge_{policy}_delay") for policy in ("left", "right", "fair")),
            ("nangate45", "elastic_depth_2_compact"), ("sky130hd", "elastic_depth_2_sky130"),
            ("nangate45", "elastic_depth_2_sr"), ("sky130hd", "elastic_depth_2_sr_sky130"),
        )},
        "fifo_routed_timing": {
            design: json.loads(path.read_text(encoding="utf-8"))
            for design in ("elastic_depth_2_compact", "elastic_depth_2_sr")
            if (path := root / "measurements" / design / "latency.json").is_file()
        },
        "scalar_bundled_data": {
            "data_max": data, "request_min": req, "observed_margin_ns": scalar_margin,
            "constraints_met": bool(data and req and data["slack_ns"] >= 0 and req["slack_ns"] >= 0),
            "timed_netlist_simulation_passed": bool(
                re.search(r"(?m)^SCALAR_ROUTED_TIMED_PASS ", scalar_simulation)
                and not re.search(SDF_DIAGNOSTIC, scalar_simulation, flags=re.IGNORECASE)
            ),
        },
        "request_core_interface": {
            "data_setup": timing_path(request / "data_setup.json"),
            "data_hold": timing_path(request / "data_hold.json"),
            "reset_recovery": timing_path(request / "reset_recovery.json", capture_pin="/RN"),
            "reset_removal": timing_path(request / "reset_removal.json", capture_pin="/RN"),
            "routed_reset_simulation_passed": "TESTCPU_RESET_RECOVERY_PASS" in read(root / "activity/reset_recovery/simulation.log"),
        },
        "matched_issue_power": power,
        "matched_program_pair": programmable_pair(root),
        "matched_issue_period_sweep": {
            name: period_sweep(root / "measurements" / f"issue_{name}" / "sweep")
            for name in ("request", "baseline")
        },
        "merge_contention": {
            design: json.loads(path.read_text(encoding="utf-8"))
            for design in ("merge_contention", "merge_contention_matched")
            if (path := root / "measurements" / f"{design}.json").is_file()
        },
        "async_component_area": {
            "generated_pipeline": synthesis_views(root / "program_pair_area", "merged_counter", "trial_async"),
            "scope": "isolated 32-bit cells in the same Nangate45 floorplan; local event-clock timing is outside this area experiment",
            "layouts": {name: layout(root, "nangate45", name) for name in components},
        },
        "scope": "Nangate45 typical-library estimates with extracted interconnect, Sky130HD layout checks, and one ASIC placement per design",
    }


def main() -> int:
    evidence = collect(ROOT)
    path = ROOT / "evidence.json"
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(f"OpenROAD evidence -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
