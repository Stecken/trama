from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .model import Graph
from .simulator import SimulationResult
from .toolchain import eda_runtime_env, resolve_tool, run_eda_command, runtime_metadata


HDL_OBSERVABLE_PREFIX = "TRAMA_HDL_OBSERVABLES_JSON:"


class HDLSimulationError(RuntimeError):
    pass


@dataclass(frozen=True)
class HDLSimulator:
    name: str
    compile_command: list[str]
    run_command: list[str]
    backend: str = "native"
    version: str | None = None


def discover_hdl_simulator(eda_backend: str | None = None) -> HDLSimulator | None:
    iverilog = resolve_tool("iverilog", backend=eda_backend)
    vvp = resolve_tool("vvp", backend=eda_backend)
    if iverilog.available and vvp.available and iverilog.path and vvp.path:
        return HDLSimulator(
            name="iverilog",
            compile_command=[iverilog.path],
            run_command=[vvp.path],
            backend=iverilog.backend or "native",
            version=iverilog.version,
        )
    return None


def normalize_tnet_observables(simulation: SimulationResult | None) -> dict[str, Any]:
    if simulation is None:
        return {}
    return {
        "outputs": simulation.outputs,
        "produced_output_counts": simulation.produced_output_counts,
        "final_service_state": simulation.final_service_state,
        "final_register_state": simulation.final_register_state,
        "reference_final_register_state": simulation.reference_final_register_state,
        "reference_match": simulation.reference_match,
    }


def normalize_hdl_observables(raw: dict[str, Any] | None) -> dict[str, Any]:
    if raw is None:
        return {}
    return {
        "outputs": raw.get("outputs", {}),
        "produced_output_counts": raw.get("produced_output_counts", {}),
        "final_service_state": raw.get("final_service_state", {}),
        "final_register_state": raw.get("final_register_state", {}),
        "reference_final_register_state": raw.get("reference_final_register_state", {}),
        "reference_match": raw.get("reference_match"),
    }


def compare_observables(
    tnet_observables: dict[str, Any],
    hdl_observables: dict[str, Any],
) -> list[dict[str, Any]]:
    differences: list[dict[str, Any]] = []
    keys = sorted(set(tnet_observables) | set(hdl_observables))
    for key in keys:
        left = _canonical(tnet_observables.get(key))
        right = _canonical(hdl_observables.get(key))
        if left != right:
            differences.append(
                {
                    "observable": key,
                    "tnet": tnet_observables.get(key),
                    "hdl": hdl_observables.get(key),
                }
            )
    return differences


def run_hdl_equivalence(
    graph: Graph,
    simulation: SimulationResult | None,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    require_hdl_sim: bool = False,
    eda_backend: str | None = None,
) -> dict[str, Any]:
    tnet_observables = normalize_tnet_observables(simulation)
    base = {
        "source_file": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "tnet_simulation_summary": _tnet_summary(simulation),
        "hdl_simulation_summary": {},
        "compared_observables": sorted(tnet_observables.keys()),
        "match": None,
        "status": "skipped",
        "reason": "",
        "differences": [],
        "limitations": [
            "HDL harness is a behavioral observable bridge over the generated component backend",
            "cycle-by-cycle timing is not compared",
            "post-synthesis and physical timing behavior are not proven",
        ],
        "metadata": runtime_metadata(eda_backend, include_tools=False),
    }

    if simulation is None:
        return base | {"reason": "TNet simulation was not run"}

    simulator = discover_hdl_simulator(eda_backend)
    if simulator is None:
        if require_hdl_sim:
            return base | {"reason": "no HDL simulator found"}
        return base | {"reason": "no HDL simulator found"}

    compile_result = _run_iverilog(simulator, out_dir)
    if compile_result["returncode"] != 0:
        return base | {
            "status": "failed",
            "reason": "HDL compile failed",
            "hdl_simulation_summary": compile_result,
            "match": False,
        }

    run_result = _run_vvp(simulator, out_dir)
    raw_hdl = _parse_hdl_observables(run_result.get("stdout", ""))
    hdl_observables = normalize_hdl_observables(raw_hdl)
    differences = compare_observables(tnet_observables, hdl_observables)
    match = not differences and raw_hdl is not None and run_result["returncode"] == 0
    status = "passed" if match else "failed"
    reason = "" if match else "observable mismatch or HDL simulation failure"

    return base | {
        "hdl_simulation_summary": {
            "simulator": simulator.name,
            "backend": simulator.backend,
            "tool_version": simulator.version,
            "compile": compile_result,
            "run": run_result,
            "observables": hdl_observables,
        },
        "match": match,
        "status": status,
        "reason": reason,
        "differences": differences,
    }


def write_equivalence_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _run_iverilog(simulator: HDLSimulator, out_dir: Path) -> dict[str, Any]:
    output = (out_dir / "hdl_sim.out").resolve()
    component_library = out_dir / "async_components.sv"
    command = simulator.compile_command + [
        "-g2012",
        "-o",
        str(output),
        str((out_dir / "top.sv").resolve()),
    ]
    if component_library.exists():
        command.append(str(component_library.resolve()))
    command.append(str((out_dir / "tb.sv").resolve()))
    return _run_command(command, out_dir, simulator.backend)


def _run_vvp(simulator: HDLSimulator, out_dir: Path) -> dict[str, Any]:
    command = simulator.run_command + [str((out_dir / "hdl_sim.out").resolve())]
    return _run_command(command, out_dir, simulator.backend)


def _run_command(command: list[str], cwd: Path, eda_backend: str | None = None) -> dict[str, Any]:
    return run_eda_command(command, cwd, backend=eda_backend).to_dict()


def _parse_hdl_observables(stdout: str) -> dict[str, Any] | None:
    for line in stdout.splitlines():
        if line.startswith(HDL_OBSERVABLE_PREFIX):
            payload = line[len(HDL_OBSERVABLE_PREFIX) :].strip()
            return json.loads(payload)
    return None


def _tnet_summary(simulation: SimulationResult | None) -> dict[str, Any]:
    if simulation is None:
        return {"run": False}
    return {
        "run": True,
        "step_count": simulation.step_count,
        "quiesced": simulation.quiesced,
        "stuck": simulation.stuck,
        "max_steps_reached": simulation.max_steps_reached,
        "produced_output_counts": simulation.produced_output_counts,
    }


def _canonical(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True))
