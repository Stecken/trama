from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from . import __version__
from .hdl_sim import (
    HDL_SIM_TIMEOUT_SECONDS,
    compare_fixture_trace,
    discover_hdl_simulator,
    normalize_hdl_observables,
    normalize_tnet_observables,
)
from .model import Graph
from .rtl_simbench import SMOKE_PASS, read_trace, testbench_module, testcpu_request_stream
from .simulator import SimulationResult
from .toolchain import resolve_tool, run_eda_command, runtime_metadata


SYNTHESIS_LIMITATIONS = [
    "v1.3 validates syntax/synthesis only when local tools are available",
    "post-synthesis simulation compares observables, not cycle-by-cycle timing",
    "place-and-route, post-layout timing, and silicon correctness are not proven",
    "bundled-data delay matching remains an explicit timing limitation",
]


def discover_synthesis_tools(eda_backend: str | None = None) -> dict[str, str]:
    tools: dict[str, str] = {}
    for name in ("yosys", "iverilog", "vvp"):
        info = resolve_tool(name, backend=eda_backend, include_version=False)
        if info.available and info.path:
            tools[name] = info.path
    return tools


def run_synthesis_validation(
    graph: Graph,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    simulation: SimulationResult | None = None,
    require_synth: bool = False,
    post_synth_sim: bool = False,
    require_post_synth_sim: bool = False,
    eda_backend: str | None = None,
    testbench_error: str | None = None,
    fixture: dict[str, Any] | None = None,
) -> dict[str, Any]:
    asic_dir = out_dir / "asic"
    synth_dir = asic_dir / "synth"
    reports_dir = asic_dir / "reports"
    synth_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    tools = discover_synthesis_tools(eda_backend)
    yosys_info = resolve_tool("yosys", backend=eda_backend)
    selected = "yosys" if "yosys" in tools else None
    base: dict[str, Any] = {
        "source_file": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "selected_tool": selected,
        "discovered_tools": tools,
        "commands_run": [],
        "status": "skipped",
        "reason": "",
        "generated_netlist_path": None,
        "artifacts": {
            "synthesis_json": str(reports_dir / "synthesis.json"),
            "netlist": str(synth_dir / "top_synth.v"),
            "yosys_log": str(synth_dir / "yosys.log"),
            "yosys_stats": str(synth_dir / "yosys_stats.txt"),
        },
        "warnings": [],
        "errors": [],
        "unsupported_constructs": [],
        "area_stat_summary": {},
        "limitations": SYNTHESIS_LIMITATIONS,
        "post_synth_equivalence": None,
        "metadata": runtime_metadata(eda_backend, include_tools=False),
        "tool_versions": {
            "yosys": yosys_info.version if yosys_info.available else None,
        },
    }

    if selected is None:
        result = base | {"reason": "no Yosys synthesis tool found"}
        if post_synth_sim or require_post_synth_sim:
            result["post_synth_equivalence"] = post_synth_equivalence_skipped(
                graph,
                simulation,
                out_dir,
                source_file,
                entry,
                reason="synthesized netlist unavailable",
                eda_backend=eda_backend,
            )
        return result

    script = asic_dir / "flow" / "yosys_synth.ys"
    if not script.exists():
        result = base | {
            "status": "failed",
            "reason": "ASIC flow Yosys script is missing; run --asic-flow first",
        }
        if post_synth_sim or require_post_synth_sim:
            result["post_synth_equivalence"] = post_synth_equivalence_skipped(
                graph,
                simulation,
                out_dir,
                source_file,
                entry,
                reason="synthesized netlist unavailable",
                eda_backend=eda_backend,
            )
        return result

    command = [tools["yosys"], "-s", "yosys_synth.ys"]
    run = _run_command(command, asic_dir / "flow", eda_backend)
    transcript = f"{run['stdout']}\n{run['stderr']}"
    parsed = parse_yosys_output(transcript)
    log_path = synth_dir / "yosys.log"
    log_path.write_text(
        f"command: {' '.join(command)}\n\nSTDOUT:\n{run['stdout']}\n\nSTDERR:\n{run['stderr']}\n",
        encoding="utf-8",
    )
    stats_path = synth_dir / "yosys_stats.txt"
    if not stats_path.exists() and (asic_dir / "reports" / "yosys_stat.txt").exists():
        shutil.copyfile(asic_dir / "reports" / "yosys_stat.txt", stats_path)
    if stats_path.exists():
        stats_text = stats_path.read_text(encoding="utf-8")
        parsed_stats = parse_yosys_output(stats_text)
        parsed["area_stat_summary"].update(parsed_stats["area_stat_summary"])

    netlist = synth_dir / "top_synth.v"
    if run["returncode"] != 0:
        status = "failed"
        reason = "Yosys synthesis failed"
    elif netlist.exists():
        status = "synthesis_passed"
        reason = ""
    else:
        status = "syntax_passed"
        reason = "Yosys completed but no synthesized netlist was produced"

    result = base | {
        "commands_run": [command],
        "status": status,
        "reason": reason,
        "generated_netlist_path": str(netlist) if netlist.exists() else None,
        "warnings": parsed["warnings"],
        "errors": parsed["errors"],
        "unsupported_constructs": parsed["unsupported_constructs"],
        "area_stat_summary": parsed["area_stat_summary"],
        "tool_result": run,
    }

    if post_synth_sim or require_post_synth_sim:
        result["post_synth_equivalence"] = run_post_synth_equivalence(
            graph=graph,
            simulation=simulation,
            out_dir=out_dir,
            source_file=source_file,
            entry=entry,
            netlist_path=netlist if netlist.exists() else None,
            eda_backend=eda_backend,
            testbench_error=testbench_error,
            fixture=fixture,
        )

    return result


def write_synthesis_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_post_synth_equivalence_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_yosys_output(text: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    unsupported: list[str] = []
    stats: dict[str, int] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lowered = line.lower()
        if "warning:" in lowered:
            warnings.append(line)
        if re.search(r"\berror:", lowered):
            errors.append(line)
        if "unsupported" in lowered or "not supported" in lowered:
            unsupported.append(line)
        stat_match = re.match(r"Number of ([A-Za-z0-9_ /.-]+):\s+([0-9]+)", line)
        if stat_match:
            key = stat_match.group(1).strip().lower().replace(" ", "_").replace("/", "_")
            stats[key] = int(stat_match.group(2))
        cell_match = re.match(r"\$?([A-Za-z0-9_.$]+)\s+([0-9]+)$", line)
        if cell_match and line.startswith("$"):
            stats[f"cell_{cell_match.group(1).lstrip('$')}"] = int(cell_match.group(2))
    return {
        "warnings": warnings,
        "errors": errors,
        "unsupported_constructs": unsupported,
        "area_stat_summary": stats,
    }


def run_post_synth_equivalence(
    graph: Graph,
    simulation: SimulationResult | None,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    netlist_path: Path | None,
    eda_backend: str | None = None,
    testbench_error: str | None = None,
    fixture: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if netlist_path is None or not netlist_path.exists():
        return post_synth_equivalence_skipped(
            graph,
            simulation,
            out_dir,
            source_file,
            entry,
            reason="synthesized netlist unavailable",
            eda_backend=eda_backend,
        )
    simulator = discover_hdl_simulator(eda_backend)
    if simulator is None:
        return post_synth_equivalence_skipped(
            graph,
            simulation,
            out_dir,
            source_file,
            entry,
            reason="no HDL simulator found",
            eda_backend=eda_backend,
        )
    if testbench_error or (simulation is not None and (not simulation.quiesced or simulation.invariant_violations)):
        return post_synth_equivalence_skipped(
            graph, simulation, out_dir, source_file, entry,
            reason=testbench_error or "TNet fixture did not complete without invariant violations",
            eda_backend=eda_backend,
        )
    if simulation is not None and testcpu_request_stream(graph):
        return post_synth_equivalence_skipped(
            graph, simulation, out_dir, source_file, entry,
            reason="mapped TestCPU port interface has no architectural state probes",
            eda_backend=eda_backend,
        )

    asic_dir = out_dir / "asic"
    output = asic_dir / "synth" / "post_synth_sim.out"
    compile_command = simulator.compile_command + [
        "-g2012",
        "-s", testbench_module(graph),
        "-o",
        str(output.resolve()),
        str(netlist_path.resolve()),
        str((out_dir / "tb.sv").resolve()),
    ]
    compile_result = _run_command(compile_command, out_dir, simulator.backend)
    run_result: dict[str, Any] | None = None
    raw_hdl: dict[str, Any] | None = None
    hdl_observables: dict[str, Any] = {}
    comparison: dict[str, Any] = {"differences": []}
    match = False
    status = "failed"
    reason = "post-synthesis HDL compile failed"
    if compile_result["returncode"] == 0:
        run_command = simulator.run_command + [str(output.resolve())]
        run_result = _run_command(run_command, out_dir, simulator.backend)
        stdout = run_result.get("stdout", "")
        if simulation is None:
            run_ok = SMOKE_PASS in stdout.splitlines() and run_result["returncode"] == 0
            match = None
            status = "post_synth_sim_ran" if run_ok else "failed"
            reason = (
                "TNet simulation was not run; post-synthesis simulation was not compared"
                if run_ok
                else "post-synthesis simulation failure"
            )
        else:
            raw_hdl = read_trace(graph, stdout)
            hdl_observables = normalize_hdl_observables(raw_hdl)
            run_ok = raw_hdl is not None and run_result["returncode"] == 0
            tnet_observables = normalize_tnet_observables(simulation)
            reason = "post-synthesis simulation did not yield a complete trace"
            if run_ok:
                comparison = compare_fixture_trace(graph, fixture, tnet_observables, hdl_observables)
                match = comparison["match"]
                status = "skipped" if match is None else ("post_synth_sim_passed" if match else "failed")
                reason = comparison.get("reason", "" if match else "post-synthesis observable mismatch")
        if run_result.get("timed_out"):
            reason = "post-synthesis simulation exceeded the wall-clock limit"

    return {
        "source_file": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "status": status,
        "reason": reason,
        "netlist_path": str(netlist_path),
        "simulator": simulator.name,
        "backend": simulator.backend,
        "tool_version": simulator.version,
        "commands_run": [compile_command] + ([run_result["command"]] if run_result else []),
        "compile": compile_result,
        "run": run_result,
        "match": match,
        "observables": hdl_observables,
        **comparison,
        "limitations": SYNTHESIS_LIMITATIONS,
        "metadata": runtime_metadata(eda_backend, include_tools=False),
    }


def post_synth_equivalence_skipped(
    graph: Graph,
    simulation: SimulationResult | None,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    reason: str,
    eda_backend: str | None = None,
) -> dict[str, Any]:
    return {
        "source_file": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "status": "skipped",
        "reason": reason,
        "netlist_path": None,
        "simulator": None,
        "commands_run": [],
        "match": None,
        "differences": [],
        "limitations": SYNTHESIS_LIMITATIONS,
        "metadata": runtime_metadata(eda_backend, include_tools=False),
    }


def _run_command(command: list[str], cwd: Path, eda_backend: str | None = None) -> dict[str, Any]:
    timeout = HDL_SIM_TIMEOUT_SECONDS if Path(command[0]).stem.lower() == "vvp" else None
    return run_eda_command(command, cwd, backend=eda_backend, timeout=timeout).to_dict()
