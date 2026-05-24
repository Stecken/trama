from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import __version__
from .hdl_sim import (
    HDL_OBSERVABLE_PREFIX,
    compare_observables,
    discover_hdl_simulator,
    eda_runtime_env,
    normalize_hdl_observables,
    normalize_tnet_observables,
)
from .model import Graph
from .simulator import SimulationResult


SYNTHESIS_LIMITATIONS = [
    "v1.3 validates syntax/synthesis only when local tools are available",
    "post-synthesis simulation compares observables, not cycle-by-cycle timing",
    "place-and-route, post-layout timing, and silicon correctness are not proven",
    "bundled-data delay matching remains an explicit timing limitation",
]


def discover_synthesis_tools() -> dict[str, str]:
    tools: dict[str, str] = {}
    for name in ("yosys", "iverilog", "vvp"):
        executable = shutil.which(name)
        if executable:
            tools[name] = executable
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
) -> dict[str, Any]:
    asic_dir = out_dir / "asic"
    synth_dir = asic_dir / "synth"
    reports_dir = asic_dir / "reports"
    synth_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    tools = discover_synthesis_tools()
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
            )
        return result

    command = [tools["yosys"], "-s", "yosys_synth.ys"]
    run = _run_command(command, asic_dir / "flow")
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
) -> dict[str, Any]:
    if netlist_path is None or not netlist_path.exists():
        return post_synth_equivalence_skipped(
            graph,
            simulation,
            out_dir,
            source_file,
            entry,
            reason="synthesized netlist unavailable",
        )
    if simulation is None:
        return post_synth_equivalence_skipped(
            graph,
            simulation,
            out_dir,
            source_file,
            entry,
            reason="TNet simulation was not run",
        )
    simulator = discover_hdl_simulator()
    if simulator is None:
        return post_synth_equivalence_skipped(
            graph,
            simulation,
            out_dir,
            source_file,
            entry,
            reason="no HDL simulator found",
        )

    asic_dir = out_dir / "asic"
    output = asic_dir / "synth" / "post_synth_sim.out"
    compile_command = simulator.compile_command + [
        "-g2012",
        "-o",
        str(output.resolve()),
        str(netlist_path.resolve()),
        str((out_dir / "tb.sv").resolve()),
    ]
    compile_result = _run_command(compile_command, out_dir)
    run_result: dict[str, Any] | None = None
    raw_hdl: dict[str, Any] | None = None
    differences: list[dict[str, Any]] = []
    match = False
    status = "failed"
    reason = "post-synthesis HDL compile failed"
    if compile_result["returncode"] == 0:
        run_command = simulator.run_command + [str(output.resolve())]
        run_result = _run_command(run_command, out_dir)
        raw_hdl = _parse_observables(run_result.get("stdout", ""))
        hdl_observables = normalize_hdl_observables(raw_hdl)
        tnet_observables = normalize_tnet_observables(simulation)
        differences = compare_observables(tnet_observables, hdl_observables)
        match = not differences and raw_hdl is not None and run_result["returncode"] == 0
        status = "post_synth_sim_passed" if match else "failed"
        reason = "" if match else "post-synthesis observable mismatch or simulation failure"

    return {
        "source_file": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "status": status,
        "reason": reason,
        "netlist_path": str(netlist_path),
        "simulator": simulator.name,
        "commands_run": [compile_command] + ([run_result["command"]] if run_result else []),
        "compile": compile_result,
        "run": run_result,
        "match": match,
        "differences": differences,
        "limitations": SYNTHESIS_LIMITATIONS,
    }


def post_synth_equivalence_skipped(
    graph: Graph,
    simulation: SimulationResult | None,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    reason: str,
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
    }


def _parse_observables(stdout: str) -> dict[str, Any] | None:
    for line in stdout.splitlines():
        if line.startswith(HDL_OBSERVABLE_PREFIX):
            return json.loads(line[len(HDL_OBSERVABLE_PREFIX) :].strip())
    return None


def _run_command(command: list[str], cwd: Path) -> dict[str, Any]:
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        env=eda_runtime_env(command),
        text=True,
        capture_output=True,
        check=False,
    )
    return {
        "command": command,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }
