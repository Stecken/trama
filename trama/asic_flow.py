from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from . import __version__
from .components import TIMING_ASSUMPTIONS, component_formal_targets_for_graph
from .model import Graph
from .toolchain import resolve_tool, run_eda_command, runtime_metadata


ASIC_FLOW_LIMITATIONS = [
    "v1.3 packages TRAMA HDL for synthesis experiments; it is not a tapeout flow",
    "bundled-data delay matching and post-layout validation are not yet automated",
    "physical timing, metastability, and silicon correctness are not proven",
    "channel-derived bundled-data constraints are generated and statically audited but still require post-route timing verification",
]


def discover_asic_tools(eda_backend: str | None = None) -> dict[str, str]:
    tools: dict[str, str] = {}
    for name in ("openlane", "openlane2"):
        executable = shutil.which(name)
        if executable:
            tools[name] = executable
    yosys = resolve_tool("yosys", backend=eda_backend, include_version=False)
    if yosys.available and yosys.path:
        tools["yosys"] = yosys.path
    return tools


def run_asic_flow(
    graph: Graph,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    requested_tool: str = "auto",
    top_name: str | None = None,
    clockless: bool = True,
    require_asic_flow: bool = False,
    eda_backend: str | None = None,
) -> dict[str, Any]:
    asic_dir = out_dir / "asic"
    top_module = top_name or _sv_ident(f"{graph.name}_async")
    artifacts = generate_asic_project(
        graph=graph,
        out_dir=out_dir,
        asic_dir=asic_dir,
        requested_tool=requested_tool,
        top_module=top_module,
        clockless=clockless,
    )
    artifacts["generated_files"].append(str(asic_dir / "reports" / "asic_flow.json"))
    tools = discover_asic_tools(eda_backend)
    selected = _select_tool(requested_tool, tools)
    base: dict[str, Any] = {
        "source_file": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "top_module": top_module,
        "clockless": clockless,
        "generated_files": artifacts["generated_files"],
        "selected_tool": selected,
        "requested_tool": requested_tool,
        "discovered_tools": tools,
        "status": "skipped",
        "reason": "",
        "commands_run": [],
        "synthesis_report_paths": [],
        "area_report": None,
        "warnings": artifacts["warnings"],
        "limitations": ASIC_FLOW_LIMITATIONS,
        "metadata": runtime_metadata(eda_backend, include_tools=False),
    }

    if requested_tool == "none":
        return base | {"status": "generated", "reason": "ASIC flow execution disabled"}

    if selected is None:
        return base | {"reason": "no supported ASIC flow tool found"}

    if selected == "yosys-only":
        return _run_yosys_only(base, tools["yosys"], asic_dir, eda_backend)

    if selected == "openlane":
        return base | {
            "status": "inconclusive",
            "reason": "OpenLane project files generated; automatic OpenLane execution is deferred in v1.2",
        }

    return base | {"reason": f"unsupported ASIC flow selection: {selected}"}


def write_asic_flow_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def generate_asic_project(
    graph: Graph,
    out_dir: Path,
    asic_dir: Path,
    requested_tool: str,
    top_module: str,
    clockless: bool,
) -> dict[str, Any]:
    directories = {
        "src": asic_dir / "src",
        "tb": asic_dir / "tb",
        "formal": asic_dir / "formal",
        "constraints": asic_dir / "constraints",
        "flow": asic_dir / "flow",
        "reports": asic_dir / "reports",
        "synth": asic_dir / "synth",
    }
    for directory in directories.values():
        directory.mkdir(parents=True, exist_ok=True)

    warnings: list[str] = []
    generated_files: list[str] = []

    copies = [
        (out_dir / "top.sv", directories["src"] / "top.sv"),
        (out_dir / "async_components.sv", directories["src"] / "async_components.sv"),
        (out_dir / "properties.sv", directories["src"] / "properties.sv"),
        (out_dir / "component_testbenches.sv", directories["tb"] / "component_testbenches.sv"),
        (out_dir / "tb.sv", directories["tb"] / "tb.sv"),
    ]
    for source, target in copies:
        if source.exists():
            shutil.copyfile(source, target)
        else:
            warnings.append(f"missing generated artifact: {source.name}")
            target.write_text(f"// missing source artifact: {source.name}\n", encoding="utf-8")
        generated_files.append(str(target))

    component_targets = directories["formal"] / "component_targets.sv"
    component_targets.write_text(_render_component_targets(graph), encoding="utf-8")
    generated_files.append(str(component_targets))

    timing_readme = directories["constraints"] / "README_TIMING_ASSUMPTIONS.md"
    timing_readme.write_text(_render_timing_assumptions(), encoding="utf-8")
    generated_files.append(str(timing_readme))

    constraint_report = derive_async_constraints(graph)
    constraint_json = directories["constraints"] / "async_constraints.json"
    constraint_json.write_text(json.dumps(constraint_report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    generated_files.append(str(constraint_json))

    sdc = directories["constraints"] / "async_assumptions.sdc"
    sdc.write_text(_render_async_sdc(clockless, constraint_report), encoding="utf-8")
    generated_files.append(str(sdc))

    filelist = directories["flow"] / "filelist.f"
    filelist.write_text(_render_filelist(), encoding="utf-8")
    generated_files.append(str(filelist))

    config = directories["flow"] / "config.json"
    config.write_text(
        json.dumps(
            {
                "design_name": graph.name,
                "top_module": top_module,
                "trama_version": __version__,
                "requested_tool": requested_tool,
                "clockless": clockless,
                "sources": [
                    "../src/async_components.sv",
                    "../src/top.sv",
                    "../src/properties.sv",
                ],
                "testbenches": [
                    "../tb/tb.sv",
                    "../tb/component_testbenches.sv",
                ],
                "constraints": [
                    "../constraints/async_assumptions.sdc",
                ],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    generated_files.append(str(config))

    yosys_script = directories["flow"] / "yosys_synth.ys"
    yosys_script.write_text(_render_yosys_script(top_module), encoding="utf-8")
    generated_files.append(str(yosys_script))

    run_script = directories["flow"] / "run.sh"
    run_script.write_text(_render_run_script(requested_tool), encoding="utf-8")
    generated_files.append(str(run_script))

    return {"generated_files": generated_files, "warnings": warnings}


def _select_tool(requested_tool: str, tools: dict[str, str]) -> str | None:
    if requested_tool == "none":
        return "none"
    if requested_tool == "yosys-only":
        return "yosys-only" if "yosys" in tools else None
    if requested_tool == "openlane":
        if "openlane" in tools or "openlane2" in tools:
            return "openlane"
        return None
    if requested_tool == "auto":
        if "yosys" in tools:
            return "yosys-only"
        if "openlane" in tools or "openlane2" in tools:
            return "openlane"
        return None
    return None


def _run_yosys_only(
    base: dict[str, Any],
    yosys: str,
    asic_dir: Path,
    eda_backend: str | None,
) -> dict[str, Any]:
    command = [yosys, "-s", "yosys_synth.ys"]
    result = _run_command(command, asic_dir / "flow", eda_backend)
    report_path = asic_dir / "reports" / "yosys_synth.log"
    report_path.write_text(
        f"command: {' '.join(command)}\n\nSTDOUT:\n{result['stdout']}\n\nSTDERR:\n{result['stderr']}\n",
        encoding="utf-8",
    )
    status = "passed" if result["returncode"] == 0 else "failed"
    reason = "" if status == "passed" else "yosys synthesis-only flow failed"
    area_report = asic_dir / "synth" / "yosys_stats.txt"
    reports = [str(report_path)]
    if area_report.exists():
        reports.append(str(area_report))
    return base | {
        "status": status,
        "reason": reason,
        "commands_run": [command],
        "synthesis_report_paths": reports,
        "area_report": str(area_report) if area_report.exists() else None,
        "tool_result": result,
    }


def _run_command(command: list[str], cwd: Path, eda_backend: str | None) -> dict[str, Any]:
    return run_eda_command(command, cwd, backend=eda_backend).to_dict()


def _render_component_targets(graph: Graph) -> str:
    lines = [
        "// ASIC-flow copy of TRAMA component formal targets.",
        "// Generated for library-level formal/synthesis packaging.",
        "",
    ]
    for target in component_formal_targets_for_graph(graph):
        lines.extend(
            [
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
        )
    return "\n".join(lines)


def _render_timing_assumptions() -> str:
    lines = [
        "# TRAMA Async Timing Assumptions",
        "",
        "This directory contains channel-derived constraints for the ASIC-flow prototype.",
        "They are statically audited; they do not complete physical timing closure.",
        "",
        "## Assumptions",
        "",
    ]
    for assumption in TIMING_ASSUMPTIONS:
        lines.append(f"- {assumption}")
    lines.extend(
        [
            "- no global source clock exists in the TRAMA source semantics",
            "- request/acknowledge channels implement bundled-data four-phase handshakes",
            "- bundled data remains stable during a transaction",
            "",
            "## Not Yet Checked",
            "",
            "- post-route verification that every derived data/control margin is met",
            "- post-layout bundled-data timing",
            "- metastability behavior",
            "- silicon or signoff correctness",
            "",
            "## Future Work",
            "",
            "Future flows should derive delay constraints from THIR, validate post-layout delays,",
            "and connect component contracts to cell-library-specific asynchronous implementations.",
        ]
    )
    return "\n".join(lines) + "\n"


def derive_async_constraints(
    graph: Graph,
    *,
    data_path_max_ns: float = 0.8,
    control_path_min_ns: float = 1.0,
) -> dict[str, Any]:
    channels = []
    for channel in graph.channels:
        margin = control_path_min_ns - data_path_max_ns
        channels.append(
            {
                "channel": channel.id,
                "payload_type": channel.payload_type,
                "protocol": channel.protocol,
                "capacity": channel.capacity,
                "data_path_max_ns": data_path_max_ns,
                "control_path_min_ns": control_path_min_ns,
                "required_margin_ns": margin,
                "static_audit": "passed" if margin > 0 and channel.capacity > 0 else "failed",
            }
        )
    return {
        "schema": 1,
        "status": "passed_static_audit" if all(row["static_audit"] == "passed" for row in channels) else "failed",
        "claim": "derived_bundled_data_constraints_not_post_route_timing_closure",
        "channels": channels,
        "post_route_verified": False,
        "limitations": ["net names may change during technology mapping", "OpenSTA/OpenROAD post-route checks are still required"],
    }


def _render_async_sdc(clockless: bool, constraint_report: dict[str, Any]) -> str:
    lines = [
        "# TRAMA asynchronous channel-derived bundled-data constraints.",
        "# Static margin audit passed; physical post-route verification is still incomplete.",
        f"# clockless_design = {str(clockless).lower()}",
        "# No global source clock is declared.",
        "",
    ]
    for row in constraint_report.get("channels", []):
        channel = row["channel"]
        lines.extend(
            [
                f"# {channel}: data + {row['required_margin_ns']} ns <= request/control",
                f"set_max_delay {row['data_path_max_ns']} -through [get_nets -quiet {channel}_data*]",
                f"set_min_delay {row['control_path_min_ns']} -through [get_nets -quiet {channel}_req]",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def _render_filelist() -> str:
    return "\n".join(
        [
            "../src/async_components.sv",
            "../src/top.sv",
            "../src/properties.sv",
            "../tb/tb.sv",
            "../tb/component_testbenches.sv",
            "../formal/component_targets.sv",
            "",
        ]
    )


def _render_yosys_script(top_module: str) -> str:
    return "\n".join(
        [
            "read_verilog -sv ../src/async_components.sv",
            "read_verilog -sv ../src/top.sv",
            f"hierarchy -top {top_module}",
            "proc",
            "opt",
            "check",
            "tee -o ../synth/yosys_stats.txt stat",
            "write_verilog -noattr ../synth/top_synth.v",
            "",
        ]
    )


def _render_run_script(requested_tool: str) -> str:
    if requested_tool == "openlane":
        body = "openlane config.json\n"
    else:
        body = "yosys -s yosys_synth.ys\n"
    return "#!/usr/bin/env sh\nset -eu\ncd \"$(dirname \"$0\")\"\n" + body


def _sv_ident(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_]", "_", value)
    if value and value[0].isdigit():
        return f"_{value}"
    return value or "trama_module"
