from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .effects import counter_call_chains
from .merge_schedule import find_merge_schedule, supports_schedule_search
from .model import Graph
from .rtl_simbench import read_trace, testbench_module, testcpu_request_stream
from .simulator import SimulationResult
from .toolchain import eda_runtime_env, resolve_tool, run_eda_command, runtime_metadata


HDL_SIM_TIMEOUT_SECONDS = 60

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


def compare_fixture_trace(
    graph: Graph, fixture: dict[str, Any] | None, tnet: dict[str, Any], hdl: dict[str, Any],
) -> dict[str, Any]:
    differences = compare_observables(tnet, hdl)
    result = {"match": not differences, "differences": differences}
    if not any(node.kind == "Merge" for node in graph.nodes) and not any(len(chain) > 1 for chain in counter_call_chains(graph).values()):
        return result
    if not differences:
        return result | {"merge_schedule": {"status": "simulator_order"}}
    if fixture is None or not supports_schedule_search(graph):
        return result | {"match": None, "reason": "alternate merge schedule was not checked"}
    if any(d["observable"] not in {"outputs", "produced_output_counts", "final_service_state"} for d in differences):
        return result
    outputs = hdl["outputs"]
    if hdl["produced_output_counts"] != {port: len(words) for port, words in outputs.items()}:
        return result
    schedule = find_merge_schedule(graph, fixture, outputs, final_services=hdl.get("final_service_state"))
    result["merge_schedule"] = schedule
    if schedule["status"] == "witness":
        return result | {"match": True, "differences": []}
    if schedule["status"] == "state_limit":
        return result | {"match": None, "reason": "TNet merge schedule search reached its state limit"}
    return result | {"reason": "no complete TNet schedule produces the observed outputs and service state"}


def run_hdl_equivalence(
    graph: Graph,
    simulation: SimulationResult | None,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    eda_backend: str | None = None,
    testbench_error: str | None = None,
    fixture: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cpu = testcpu_request_stream(graph)
    if cpu and simulation is not None:
        regs = simulation.final_register_state.get("regs0", {})
        mem = simulation.final_memory_state.get("mem0", {})
        tnet_observables = {
            "outputs": simulation.outputs,
            "produced_output_counts": simulation.produced_output_counts,
            "registers": {str(i): regs.get(str(i), 0) & 0xFFFFFFFF for i in range(32)},
            "memory": {str(i): mem.get(str(i), 0) for i in range(0, 1024, 4)},
        }
    else:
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
            "fixture compares observed transactions on the generated DUT ports",
            "cycle-by-cycle timing is not compared",
            "post-synthesis and physical timing behavior are not proven",
        ],
        "metadata": runtime_metadata(eda_backend, include_tools=False),
    }

    if simulation is None:
        return base | {"reason": "TNet simulation was not run"}

    simulator = discover_hdl_simulator(eda_backend)
    if simulator is None:
        return base | {"reason": "no HDL simulator found"}
    if testbench_error:
        return base | {"reason": testbench_error}
    if not simulation.quiesced or simulation.invariant_violations:
        return base | {"reason": "TNet fixture did not complete without invariant violations"}
    if cpu and any(item["effective_address"] not in range(0, 1024, 4) for item in simulation.effective_address_trace):
        return base | {"reason": "TestCPU fixture accesses memory outside the request RTL address window"}

    compile_result = _run_iverilog(simulator, out_dir, graph)
    if compile_result["returncode"] != 0:
        return base | {
            "status": "failed",
            "reason": "HDL compile failed",
            "hdl_simulation_summary": compile_result,
            "match": False,
        }

    run_result = _run_vvp(simulator, out_dir)
    raw_hdl = read_trace(graph, run_result.get("stdout", ""))
    hdl_observables = (raw_hdl or {}) if cpu else normalize_hdl_observables(raw_hdl)
    comparison = {"match": False, "differences": [], "reason": "HDL simulation did not yield a complete trace"}
    if raw_hdl is not None and run_result["returncode"] == 0:
        comparison = compare_fixture_trace(graph, fixture, tnet_observables, hdl_observables)
    match = comparison["match"]
    status = "skipped" if match is None else ("passed" if match else "failed")
    reason = comparison.get("reason", "" if match else "observable mismatch")
    if run_result.get("timed_out"):
        reason = "HDL simulation exceeded the wall-clock limit"

    return base | {
        "hdl_simulation_summary": {
            "simulator": simulator.name,
            "backend": simulator.backend,
            "tool_version": simulator.version,
            "compile": compile_result,
            "run": run_result,
            "observables": hdl_observables,
        },
        **comparison,
        "status": status,
        "reason": reason,
    }


def write_equivalence_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _run_iverilog(simulator: HDLSimulator, out_dir: Path, graph: Graph) -> dict[str, Any]:
    output = (out_dir / "hdl_sim.out").resolve()
    component_library = out_dir / "async_components.sv"
    command = simulator.compile_command + [
        "-g2012",
        "-s", testbench_module(graph),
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
    return run_eda_command(command, cwd, backend=eda_backend, timeout=HDL_SIM_TIMEOUT_SECONDS).to_dict()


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
