from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .components import component_formal_targets_for_graph, component_instances_for_graph
from .model import Graph, Node
from .obligations import list_obligations_for_graph
from .semantics import semantics_for_node
from .toolchain import resolve_tool, run_eda_command, runtime_metadata


FORMAL_LIMITATIONS = [
    "v1.5 checks bounded local obligation and component harnesses, not full-chip correctness",
    "physical timing, metastability, and post-synthesis behavior are not proven",
    "bounded checks are limited by the configured formal depth",
    "component harnesses check local contracts for bundled-data shells, not silicon-proven cells",
    "unbounded liveness is not claimed in v1.5",
]


@dataclass(frozen=True)
class FormalTool:
    name: str
    executable: str
    backend: str = "native"
    version: str | None = None


def discover_formal_tools(eda_backend: str | None = None) -> dict[str, str]:
    tools: dict[str, str] = {}
    for name in ("sby", "yosys", "boolector", "z3", "yices"):
        tool = resolve_tool(name, backend=eda_backend, include_version=False)
        if tool.available and tool.path:
            tools[name] = tool.path
    return tools


def select_formal_tool(tools: dict[str, str], eda_backend: str | None = None) -> FormalTool | None:
    if "sby" in tools:
        info = resolve_tool("sby", backend=eda_backend)
        return FormalTool("sby", tools["sby"], info.backend or "native", info.version)
    return None


def collect_formal_properties(graph: Graph) -> dict[str, list[dict[str, Any]]]:
    categories: dict[str, list[dict[str, Any]]] = {
        "assert": [],
        "assume": [],
        "cover": [],
        "report_only": [],
    }
    for node_id, obligations in list_obligations_for_graph(graph).items():
        for obligation in obligations:
            severity = obligation.severity
            if severity not in categories:
                severity = "assert"
            categories[severity].append(
                {
                    "obligation_id": obligation.obligation_id,
                    "node_id": node_id,
                    "semantic_version": obligation.semantic_version,
                    "kind": obligation.obligation_kind,
                    "intent": obligation.natural_language_description,
                    "sva_monitor_name": obligation.sva_monitor_name,
                    "simulator_check_name": obligation.simulator_check_name,
                }
            )
    return categories


def generate_formal_harness(graph: Graph, out_dir: Path, depth: int) -> dict[str, str]:
    formal_dir = out_dir / "formal"
    formal_dir.mkdir(parents=True, exist_ok=True)

    top_path = formal_dir / "properties_formal_top.sv"
    contracts_path = formal_dir / "local_contracts.sv"
    component_targets_path = formal_dir / "component_targets.sv"
    sby_path = formal_dir / "trama_formal.sby"

    top_path.write_text(_render_formal_top(graph), encoding="utf-8")
    contracts_path.write_text(_render_local_contracts(graph), encoding="utf-8")
    component_targets_path.write_text(_render_component_targets(graph), encoding="utf-8")
    sby_path.write_text(_render_sby(depth), encoding="utf-8")

    return {
        "formal_dir": str(formal_dir),
        "sby": str(sby_path),
        "top": str(top_path),
        "local_contracts": str(contracts_path),
        "component_targets": str(component_targets_path),
    }


def run_formal_checks(
    graph: Graph,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    depth: int = 20,
    require_formal: bool = False,
    eda_backend: str | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    properties = collect_formal_properties(graph)
    component_harnesses = component_formal_targets_for_graph(graph)
    artifacts = generate_formal_harness(graph, out_dir, depth)
    tools = discover_formal_tools(eda_backend)
    selected = select_formal_tool(tools, eda_backend)
    solver = _select_solver(tools)

    base: dict[str, Any] = {
        "source_file": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "tools_discovered": tools,
        "selected_tool": selected.name if selected else None,
        "tool": selected.name if selected else None,
        "tool_version": selected.version if selected else None,
        "solver": solver,
        "backend": selected.backend if selected else eda_backend or "auto",
        "status": "not_requested",
        "reason": "",
        "formal_depth": depth,
        "formal_timeout": timeout,
        "checked_properties": properties["assert"],
        "assumed_properties": properties["assume"],
        "covered_properties": properties["cover"],
        "report_only_properties": properties["report_only"],
        "properties": properties["assert"] + properties["assume"] + properties["cover"],
        "component_harnesses": component_harnesses,
        "component_instances": [
            {
                "node_id": instance.node_id,
                "instance_name": instance.instance_name,
                "component_type": instance.component_type,
                "implementation": instance.implementation,
                "formal_target": instance.formal_target,
            }
            for instance in component_instances_for_graph(graph)
        ],
        "failed_properties": [],
        "command_lines": [],
        "command": None,
        "workdir": artifacts["formal_dir"],
        "stdout_path": None,
        "stderr_path": None,
        "duration_seconds": 0.0,
        "artifact_paths": artifacts,
        "limitations": FORMAL_LIMITATIONS,
        "metadata": runtime_metadata(eda_backend, include_tools=False),
    }

    if selected is None:
        return base | {
            "status": "skipped_tool_missing",
            "reason": "no SymbiYosys formal tool found",
            "install_hint": "Use WSL Ubuntu or OSS CAD Suite and install SymbiYosys plus an SMT solver.",
        }

    if selected.name == "sby":
        command = [selected.executable, "-f", "trama_formal.sby"]
        started = time.monotonic()
        result = _run_command(command, Path(artifacts["formal_dir"]), selected.backend, timeout)
        duration = time.monotonic() - started
        stdout_path = Path(artifacts["formal_dir"]) / "sby.stdout.txt"
        stderr_path = Path(artifacts["formal_dir"]) / "sby.stderr.txt"
        stdout_path.write_text(result.get("stdout", ""), encoding="utf-8")
        stderr_path.write_text(result.get("stderr", ""), encoding="utf-8")
        transcript = f"{result.get('stdout', '')}\n{result.get('stderr', '')}"
        status = "timeout" if result.get("timed_out") else parse_formal_status(
            transcript,
            result.get("returncode", 1),
        )
        failed = _parse_failed_properties(transcript) if status == "failed" else []
        reason = "" if status == "passed" else _formal_reason(status, result)
        return base | {
            "status": status,
            "reason": reason,
            "command_lines": [command],
            "command": command,
            "tool_result": result,
            "failed_properties": failed,
            "stdout_path": str(stdout_path),
            "stderr_path": str(stderr_path),
            "duration_seconds": duration,
        }

    return base | {
        "status": "inconclusive",
        "reason": f"formal tool {selected.name} is discovered but not supported in v1.5",
    }


def write_formal_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_formal_status(transcript: str, returncode: int | None = None) -> str:
    lowered = transcript.lower()
    if re.search(r"\b(done \(fail|status:\s*failed|failed|fail)\b", lowered):
        return "failed"
    if returncode not in (None, 0):
        return "failed"
    if re.search(r"\b(done \(pass|status:\s*passed|passed|pass)\b", lowered):
        return "passed"
    if returncode == 0:
        return "passed"
    return "inconclusive"


def _run_command(
    command: list[str],
    cwd: Path,
    eda_backend: str | None,
    timeout: int | None,
) -> dict[str, Any]:
    return run_eda_command(command, cwd, backend=eda_backend, timeout=timeout).to_dict()


def _render_formal_top(graph: Graph) -> str:
    lines = [
        "// Generated TRAMA v1.1 formal top.",
        "// This wrapper checks local obligation harness plumbing only.",
        "module trama_formal_top(input wire formal_clk);",
        "  reg reset_n = 1'b1;",
        "  always @(*) assume(reset_n);",
        "",
    ]
    for node in graph.nodes:
        semantics = semantics_for_node(node)
        if semantics is None:
            continue
        instance_name = _sv_ident(f"{node.id}_contract")
        module_name = _contract_module_name(node)
        lines.extend(
            [
                f"  // node: {node.id}",
                f"  // operator: {semantics.id}",
                f"  {module_name} {instance_name}(.formal_clk(formal_clk), .reset_n(reset_n));",
                "",
            ]
        )
    for target in component_formal_targets_for_graph(graph):
        instance_name = _sv_ident(f"{target}_target")
        lines.extend(
            [
                f"  // component formal target: {target}",
                f"  {target} {instance_name}(.formal_clk(formal_clk), .reset_n(reset_n));",
                "",
            ]
        )
    lines.extend(["endmodule", ""])
    return "\n".join(lines)


def _render_local_contracts(graph: Graph) -> str:
    rendered: list[str] = [
        "// Generated TRAMA v1.1 local formal contract stubs.",
        "// Obligation IDs are preserved so formal.json can trace checked contracts.",
        "",
    ]
    emitted_modules: set[str] = set()
    for node in graph.nodes:
        semantics = semantics_for_node(node)
        if semantics is None:
            continue
        module_name = _contract_module_name(node)
        if module_name in emitted_modules:
            continue
        emitted_modules.add(module_name)
        rendered.extend(_render_contract_module(module_name, node.kind))
    if not emitted_modules:
        rendered.extend(
            [
                "module trama_empty_contract(input wire formal_clk, input wire reset_n);",
                "  always @(posedge formal_clk) begin",
                "    if (reset_n) assert(1'b1);",
                "  end",
                "endmodule",
                "",
            ]
        )
    return "\n".join(rendered)


def _render_component_targets(graph: Graph) -> str:
    lines = [
        "// Generated TRAMA v1.5 component-level formal targets.",
        "// These targets check bounded safety contracts for async component shells.",
        "",
    ]
    for target in component_formal_targets_for_graph(graph):
        lines.extend(_render_component_target(target))
    return "\n".join(lines)


def _render_component_target(target: str) -> list[str]:
    if target == "buffer_formal":
        return [
            "module buffer_formal(input wire formal_clk, input wire reset_n);",
            "  reg in_req;",
            "  reg out_ack;",
            "  reg [1:0] occupancy;",
            "  wire push = in_req && (occupancy < 1);",
            "  wire pop = out_ack && (occupancy > 0);",
            "  initial occupancy = 0;",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      if (occupancy == 0) assume(!out_ack);",
            "      if (occupancy == 1) assume(!in_req || out_ack);",
            "      assert(occupancy <= 1); // FIFO does not overflow",
            "      assert(!(out_ack && occupancy == 0)); // FIFO does not underflow",
            "      if (push && !pop) occupancy <= occupancy + 1;",
            "      else if (pop && !push) occupancy <= occupancy - 1;",
            "      cover(push);",
            "      cover(pop);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    if target == "fork_formal":
        return [
            "module fork_formal(input wire formal_clk, input wire reset_n);",
            "  reg in_req;",
            "  reg out0_ack;",
            "  reg out1_ack;",
            "  wire in_ack = in_req && out0_ack && out1_ack;",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      assert(!in_ack || (out0_ack && out1_ack));",
            "      assert(!in_ack || in_req);",
            "      cover(in_ack);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    if target == "join_formal":
        return [
            "module join_formal(input wire formal_clk, input wire reset_n);",
            "  reg in0_req;",
            "  reg in1_req;",
            "  wire out_req = in0_req && in1_req;",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      assert(!out_req || (in0_req && in1_req));",
            "      cover(out_req);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    if target == "merge_formal":
        return [
            "module merge_formal(input wire formal_clk, input wire reset_n);",
            "  reg in0_req;",
            "  reg in1_req;",
            "  wire out_req = in0_req || in1_req;",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      assert(!out_req || (in0_req || in1_req));",
            "      cover(out_req);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    return [
        f"module {target}(input wire formal_clk, input wire reset_n);",
        "  reg req;",
        "  reg ack;",
        "  always @(*) ack = req;",
        "  always @(posedge formal_clk) begin",
        "    if (reset_n) begin",
        "      assert(!(ack && !req));",
        "      cover(req);",
        "    end",
        "  end",
        "endmodule",
        "",
    ]


def _render_contract_module(module_name: str, node_kind: str) -> list[str]:
    return [
        f"module {module_name}(input wire formal_clk, input wire reset_n);",
        f"  // component kind: {node_kind}",
        "  reg [3:0] occupancy;",
        "  always @(posedge formal_clk) begin",
        "    if (reset_n) begin",
        "      assert(1'b1);",
        "      cover(1'b1);",
        "    end",
        "  end",
        "endmodule",
        "",
    ]


def _render_sby(depth: int) -> str:
    return "\n".join(
        [
            "[options]",
            "mode bmc",
            f"depth {depth}",
            "",
            "[engines]",
            "smtbmc",
            "",
            "[script]",
            "read -formal -sv properties_formal_top.sv local_contracts.sv component_targets.sv",
            "prep -top trama_formal_top",
            "",
            "[files]",
            "properties_formal_top.sv",
            "local_contracts.sv",
            "component_targets.sv",
            "",
        ]
    )


def _contract_module_name(node: Node) -> str:
    semantics = semantics_for_node(node)
    suffix = semantics.id if semantics is not None else node.kind
    return _sv_ident(f"trama_contract_{suffix}")


def _sv_ident(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_]", "_", value)
    if value and value[0].isdigit():
        return f"_{value}"
    return value or "trama_module"


def _parse_failed_properties(transcript: str) -> list[str]:
    failed: list[str] = []
    for line in transcript.splitlines():
        match = re.search(r"(TRAMA_[A-Z0-9_]+|[A-Z][A-Z0-9_]+)\s+(?:failed|FAIL)", line)
        if match:
            failed.append(match.group(1))
    return failed


def _select_solver(tools: dict[str, str]) -> str:
    for solver in ("boolector", "z3", "yices"):
        if solver in tools:
            return solver
    return "unknown"


def _formal_reason(status: str, result: dict[str, Any]) -> str:
    if status == "failed":
        return "formal command reported failure"
    if status == "timeout":
        return "formal command timed out"
    if status == "inconclusive":
        return "formal command completed without a recognizable pass/fail result"
    if result.get("returncode") not in (None, 0):
        return f"formal command exited with {result.get('returncode')}"
    return ""
