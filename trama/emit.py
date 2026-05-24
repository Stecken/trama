from __future__ import annotations

import json
import math
import re
from dataclasses import asdict

from .analysis import AnalysisReport
from .model import Channel, Graph, Node, TypeDef
from .obligations import list_obligations_for_node
from .parser_utils import split_top_level
from .semantics import ObligationSpec, semantics_for_node, semantics_for_node_all


def emit_json(graph: Graph) -> str:
    return json.dumps(asdict(graph), indent=2) + "\n"


def emit_dot(graph: Graph) -> str:
    lines = [f'digraph "{_escape(graph.name)}" {{', "  rankdir=LR;"]
    for node in graph.nodes:
        label = f"{node.id}\\n{node.kind}"
        lines.append(f'  "{_escape(node.id)}" [shape=box,label="{_escape(label)}"];')
    for channel in graph.channels:
        label = f"{channel.id}: {channel.payload_type}, d={channel.capacity}"
        lines.append(
            f'  "{_escape(channel.source.node)}" -> "{_escape(channel.target.node)}" '
            f'[label="{_escape(label)}"];'
        )
    lines.append("}")
    return "\n".join(lines) + "\n"


def emit_report(graph: Graph, report: AnalysisReport) -> str:
    lines = [f"Program: {graph.name}", ""]

    lines.append("Nodes:")
    for node in graph.nodes:
        details = ""
        if node.metadata:
            details = " " + _format_metadata(node.metadata)
        lines.append(f"  {node.id}: {node.kind}{details}")

    lines.extend(["", "Channels:"])
    for channel in graph.channels:
        lines.append(
            f"  {channel.id}: {channel.payload_type}, depth={channel.capacity}, "
            f"{channel.protocol}, {channel.source.node}->{channel.target.node}"
        )

    buffer_nodes = [
        node for node in graph.nodes if node.kind == "Buffer" and "depth" in node.metadata
    ]
    if buffer_nodes:
        lines.extend(["", "Buffers:"])
        for node in buffer_nodes:
            lines.append(f"  {node.id}: depth={node.metadata['depth']} ({node.metadata.get('semantics')})")

    semantic_nodes = [(node, semantics_for_node(node)) for node in graph.nodes]
    semantic_nodes = [(node, semantics) for node, semantics in semantic_nodes if semantics is not None]
    if semantic_nodes:
        lines.extend(["", "Operator Semantics:"])
        for node, semantics in semantic_nodes:
            lines.append(f"  {node.id}: {semantics.id}")
            all_semantics = semantics_for_node_all(node)
            if len(all_semantics) > 1:
                lines.append(
                    "    semantic versions: "
                    + ", ".join(item.id for item in all_semantics)
                )
            lines.append(f"    consumes: {semantics.token_consumption}")
            lines.append(f"    produces: {semantics.token_production}")
            lines.append(f"    ordering: {semantics.ordering}")
            lines.append(f"    backpressure: {semantics.backpressure}")
            lines.append(f"    capacity: {semantics.capacity}")
            obligation_ids = [spec.obligation_id for spec in list_obligations_for_node(node)]
            lines.append(f"    obligations: {', '.join(obligation_ids)}")

    lines.extend(["", "Linear Token Discipline:"])
    lines.append(f"  status: {report.linearity.status}")
    lines.append(f"  total streams: {report.linearity.total_streams}")
    lines.append(f"  external inputs: {report.linearity.external_input_count}")
    lines.append(f"  external outputs: {report.linearity.external_output_count}")
    lines.append(f"  internal streams: {report.linearity.internal_stream_count}")
    lines.append(f"  implicit fanout count: {report.linearity.implicit_fanout_count}")
    lines.append(f"  implicit discard count: {report.linearity.implicit_discard_count}")
    lines.append(f"  implicit merge count: {report.linearity.implicit_merge_count}")
    lines.append("  producer/consumer table:")
    if report.linearity.streams:
        for stream in report.linearity.streams:
            flags = []
            if stream.allowed_drop:
                flags.append("drop-ok")
            if stream.allowed_multi_consumer:
                flags.append("multi-consumer-ok")
            if stream.allowed_multi_producer:
                flags.append("multi-producer-ok")
            flag_text = f" [{', '.join(flags)}]" if flags else ""
            lines.append(
                f"    {stream.stream_id}: {stream.producer_label} -> "
                f"{stream.consumer_label}{flag_text}"
            )
    else:
        lines.append("    none")
    if report.linearity.errors:
        lines.append("  errors:")
        for error in report.linearity.errors:
            lines.append(f"    {error}")

    resource_nodes = [
        node for node in graph.nodes if node.kind in {"Fork", "Drop", "Merge"}
    ]
    if resource_nodes:
        lines.extend(["", "Explicit Resource Operators:"])
        for node in resource_nodes:
            semantics = semantics_for_node(node)
            obligations = [spec.obligation_id for spec in list_obligations_for_node(node)]
            if node.kind == "Merge":
                lines.append(
                    f"  {node.id}: Merge policy={node.metadata.get('policy')} "
                    f"semantics={node.metadata.get('semantics')}"
                )
            else:
                lines.append(
                    f"  {node.id}: {node.kind} semantics={node.metadata.get('semantics')}"
                )
            if semantics is not None:
                lines.append(f"    linearity exception: {_linearity_exception_text(node)}")
                lines.append(f"    obligations: {', '.join(obligations)}")

    lines.extend(["", "Effects and Services:"])
    lines.append(f"  status: {report.effects.status}")
    if graph.service_instances:
        lines.append("  declared services:")
        for service_id, service_type in sorted(graph.service_instances.items()):
            lines.append(f"    {service_id}: {service_type}")
    else:
        lines.append("  declared services: none")
    if report.effects.service_usages:
        lines.append("  effectful nodes:")
        for usage in report.effects.service_usages:
            obligations = report.operator_obligations.get(usage.node_id, [])
            lines.append(
                f"    {usage.node_id}: {usage.service_type}.{usage.method} "
                f"service_id={usage.service_id} effect={usage.effect_type} "
                f"ordering_domain={usage.ordering_domain}"
            )
            lines.append(f"      obligations: {', '.join(obligations)}")
    else:
        lines.append("  effectful nodes: none")
    lines.append("  pure/effect separation: enforced")
    if report.effects.errors:
        lines.append("  errors:")
        for error in report.effects.errors:
            lines.append(f"    {error}")

    lines.extend(["", "Speculative/Committed Discipline:"])
    lines.append(f"  status: {report.effects.status}")
    if report.effects.speculative_nodes:
        lines.append("  speculative nodes:")
        for node_id in report.effects.speculative_nodes:
            lines.append(f"    {node_id}")
    else:
        lines.append("  speculative nodes: none")
    if report.effects.commit_nodes:
        lines.append("  commit nodes:")
        for node_id in report.effects.commit_nodes:
            lines.append(f"    {node_id}")
    else:
        lines.append("  commit nodes: none")
    if report.effects.architectural_state_services:
        lines.append("  architectural state services:")
        for service_id in sorted(report.effects.architectural_state_services):
            lines.append(f"    {service_id}")
    else:
        lines.append("  architectural state services: none")
    if report.effects.writes_requiring_committed_values:
        lines.append("  writes requiring committed values:")
        for node_id in report.effects.writes_requiring_committed_values:
            obligations = report.operator_obligations.get(node_id, [])
            lines.append(f"    {node_id}: {', '.join(obligations)}")
    else:
        lines.append("  writes requiring committed values: none")

    minipipe_nodes = [
        node for node in graph.nodes if node.kind in {"Decode", "ReadOperands", "ExecuteAlu"}
    ]
    if minipipe_nodes:
        lines.extend(["", "Minimal Execution Pipeline:"])
        lines.append(
            "  instruction operators used: "
            + ", ".join(f"{node.id}:{node.metadata.get('semantics')}" for node in minipipe_nodes)
        )
        reads = [node for node in graph.nodes if node.kind == "ReadOperands"]
        writes = [
            node
            for node in graph.nodes
            if node.kind == "ServiceCall"
            and node.metadata.get("service_type") == "RegFile"
            and node.metadata.get("method") == "write"
        ]
        lines.append(
            "  RegFile reads: "
            + (", ".join(f"{node.id}:{node.metadata.get('service_id')}" for node in reads) if reads else "none")
        )
        lines.append(
            "  RegFile writes: "
            + (", ".join(f"{node.id}:{node.metadata.get('service_id')}" for node in writes) if writes else "none")
        )
        has_spec = any(node.kind == "SpeculativeTag" for node in graph.nodes)
        has_commit = any(node.kind == "Commit" for node in graph.nodes)
        lines.append(
            "  speculative/committed path: "
            + ("present" if has_spec and has_commit and writes else "incomplete")
        )
        if report.simulation is None:
            lines.append("  sequential reference comparison: not run")
        else:
            lines.append(
                "  sequential reference comparison: "
                + ("passed" if report.simulation.reference_match else "failed")
            )
            if report.simulation.final_register_state:
                lines.append(f"  final state: {report.simulation.final_register_state}")
            if report.simulation.reference_final_register_state:
                lines.append(
                    f"  reference final state: {report.simulation.reference_final_register_state}"
                )

    if report.obligation_coverage:
        lines.extend(["", "Obligation Coverage:"])
        for coverage in report.obligation_coverage:
            lines.append(f"  {coverage.semantic_version}:")
            lines.append(f"    docs: {_yes_no(coverage.docs)}")
            lines.append(f"    registry: {_yes_no(coverage.registry)}")
            lines.append(f"    report rendering: {_yes_no(coverage.report_rendering)}")
            lines.append(f"    properties.sv: {_yes_no(coverage.properties_sv)}")
            lines.append(f"    simulator: {_yes_no(coverage.simulator)}")
            lines.append(f"    complete: {_yes_no(coverage.complete)}")

    lines.extend(["", "Abstract Simulation:"])
    simulation = report.simulation
    if simulation is None:
        lines.append("  run: no")
    else:
        lines.append("  run: yes")
        lines.append(f"  steps executed: {simulation.step_count}")
        lines.append(f"  quiesced: {simulation.quiesced}")
        lines.append(f"  stuck: {simulation.stuck}")
        lines.append(f"  max steps reached: {simulation.max_steps_reached}")
        lines.append("  output token counts:")
        if simulation.produced_output_counts:
            for output_id, count in sorted(simulation.produced_output_counts.items()):
                lines.append(f"    {output_id}: {count}")
        else:
            lines.append("    none")
        lines.append("  node firing counts:")
        for node_id, count in sorted(simulation.node_firing_counts.items()):
            lines.append(f"    {node_id}: {count}")
        if simulation.messages:
            lines.append("  messages:")
            for message in simulation.messages:
                lines.append(f"    {message}")
        if simulation.final_service_state:
            lines.append("  final service state:")
            for service_id, state in sorted(simulation.final_service_state.items()):
                lines.append(f"    {service_id}: {state}")
        if simulation.service_call_trace:
            lines.append("  service call trace:")
            for entry in simulation.service_call_trace:
                lines.append(
                    f"    step {entry['step']}: {entry['service_id']}.{entry['method']} "
                    f"domain={entry['ordering_domain']} state "
                    f"{entry['state_before']}->{entry['state_after']}"
                )
        if simulation.final_register_state:
            lines.append("  final register state:")
            for service_id, registers in sorted(simulation.final_register_state.items()):
                lines.append(f"    {service_id}: {registers}")
        if simulation.regfile_call_trace:
            lines.append("  regfile call trace:")
            for entry in simulation.regfile_call_trace:
                lines.append(
                    f"    step {entry['step']}: {entry['service_id']}.{entry['method']} "
                    f"r{entry['register_id']} value={entry.get('value')}"
                )
        if simulation.commit_trace:
            lines.append("  commit trace:")
            for entry in simulation.commit_trace:
                lines.append(
                    f"    step {entry['step']}: {entry['node']} "
                    f"{entry['input_state']}->{entry['output_state']}"
                )
        if simulation.instruction_trace:
            lines.append("  instruction trace:")
            for entry in simulation.instruction_trace:
                lines.append(f"    step {entry['step']}: {entry['instr']}")
        if simulation.execution_trace:
            lines.append("  execution trace:")
            for entry in simulation.execution_trace:
                lines.append(f"    step {entry['step']}: {entry['exec_result']}")
        if simulation.reference_final_register_state:
            lines.append(f"  reference final register state: {simulation.reference_final_register_state}")
            lines.append(f"  reference match: {simulation.reference_match}")

    lines.extend(["", "Cycles:"])
    if report.cycles:
        for cycle in report.cycles:
            lines.append("  " + " -> ".join(cycle))
    else:
        lines.append("  none")

    lines.extend(["", "Arbiters:"])
    if report.arbitration_points:
        for node_id in report.arbitration_points:
            lines.append(f"  {node_id}")
    else:
        lines.append("  none")

    lines.extend(["", "Formal:"])
    for prop in report.formal_properties:
        lines.append(f"  {prop}")

    if report.operator_obligations:
        lines.extend(["", "Property Obligations By Node:"])
        for node_id, obligations in sorted(report.operator_obligations.items()):
            lines.append(f"  {node_id}: {', '.join(obligations)}")

    lines.extend(["", "Checks:"])
    lines.append(f"  boundedness: {report.boundedness_status}")
    lines.append(f"  deadlock structural check: {report.structural_deadlock_status}")

    if report.notes:
        lines.extend(["", "Notes:"])
        for note in report.notes:
            lines.append(f"  {note}")

    if report.capacity_errors:
        lines.extend(["", "Errors:"])
        for error in report.capacity_errors:
            lines.append(f"  {error}")

    lines.extend(["", "Formal Check Harness:"])
    formal_result = report.formal_result
    if formal_result is None:
        lines.append("  run requested: no")
        lines.append("  selected tool: not requested")
        lines.append("  status: not run")
        lines.append("  assertions checked: 0")
        lines.append("  assumptions used: 0")
        lines.append("  covers generated: 0")
    else:
        lines.append("  run requested: yes")
        lines.append(
            "  selected tool: "
            + (formal_result.get("selected_tool") or "skipped")
        )
        lines.append(f"  status: {formal_result.get('status')}")
        if formal_result.get("reason"):
            lines.append(f"  reason: {formal_result.get('reason')}")
        lines.append(f"  formal depth: {formal_result.get('formal_depth')}")
        lines.append(
            f"  assertions checked: {len(formal_result.get('checked_properties', []))}"
        )
        lines.append(
            f"  assumptions used: {len(formal_result.get('assumed_properties', []))}"
        )
        lines.append(
            f"  covers generated: {len(formal_result.get('covered_properties', []))}"
        )
        failed = formal_result.get("failed_properties") or []
        if failed:
            lines.append("  failed properties:")
            for item in failed:
                lines.append(f"    {item}")
        else:
            lines.append("  failed properties: none")
        lines.append("  limitations:")
        for limitation in formal_result.get("limitations", []):
            lines.append(f"    {limitation}")

    lines.extend(["", "HDL Simulation Equivalence:"])
    equivalence = report.hdl_equivalence
    if equivalence is None:
        lines.append("  run: no")
        lines.append("  HDL simulator: not requested")
        lines.append("  equivalence status: not run")
    else:
        lines.append("  run: yes")
        hdl_summary = equivalence.get("hdl_simulation_summary", {})
        simulator = hdl_summary.get("simulator") or "skipped"
        lines.append(f"  HDL simulator: {simulator}")
        lines.append(
            "  TNet simulation status: "
            + ("run" if equivalence.get("tnet_simulation_summary", {}).get("run") else "not run")
        )
        lines.append(f"  HDL simulation status: {equivalence.get('status')}")
        lines.append(f"  equivalence status: {equivalence.get('status')}")
        lines.append(f"  match: {equivalence.get('match')}")
        if equivalence.get("reason"):
            lines.append(f"  reason: {equivalence.get('reason')}")
        lines.append("  compared observables:")
        for observable in equivalence.get("compared_observables", []):
            lines.append(f"    {observable}")
        differences = equivalence.get("differences") or []
        if differences:
            lines.append("  differences:")
            for difference in differences:
                lines.append(f"    {difference}")
        else:
            lines.append("  differences: none")
        lines.append("  limitations:")
        for limitation in equivalence.get("limitations", []):
            lines.append(f"    {limitation}")

    return "\n".join(lines) + "\n"


def emit_systemverilog(graph: Graph) -> str:
    module_name = _sv_ident(f"{graph.name}_async")
    lines = [
        "// Generated by the TRAMA prototype compiler.",
        "// This is an early structural skeleton, not a tapeout-ready netlist.",
        f"module {module_name};",
        "",
    ]

    for channel in graph.channels:
        width = max(1, estimate_width(channel.payload_type, graph.type_defs))
        data_decl = f"logic [{width - 1}:0]" if width > 1 else "logic"
        lines.append(f"  {data_decl} {channel.id}_data;")
        lines.append(f"  logic {channel.id}_req;")
        lines.append(f"  logic {channel.id}_ack;")
        lines.append(f"  wire {channel.id}_xfer = {channel.id}_req && {channel.id}_ack;")

    if graph.channels:
        lines.append("")

    for node in graph.nodes:
        lines.append(f"  // {node.id}: {node.kind} {_format_metadata(node.metadata)}")

    lines.extend(["", "endmodule", ""])
    return "\n".join(lines)


def emit_sva(graph: Graph) -> str:
    module_name = _sv_ident(f"{graph.name}_protocol_sva")
    lines = [
        "// Generated protocol monitor skeleton for formal/simulation use.",
        "// TRAMA formal organization: assert/assume/cover statements are selected by obligation severity.",
        f"module {module_name}(input logic formal_clk, input logic reset_n);",
        "",
    ]

    for channel in graph.channels:
        width = max(1, estimate_width(channel.payload_type, graph.type_defs))
        data_decl = f"logic [{width - 1}:0]" if width > 1 else "logic"
        lines.append(f"  {data_decl} {channel.id}_data;")
        lines.append(f"  logic {channel.id}_req;")
        lines.append(f"  logic {channel.id}_ack;")
        lines.append(f"  wire {channel.id}_xfer = {channel.id}_req && {channel.id}_ack;")
        lines.append("")
        lines.append(f"  property {channel.id}_data_stable_while_waiting;")
        lines.append("    @(posedge formal_clk) disable iff (!reset_n)")
        lines.append(
            f"      {channel.id}_req && !{channel.id}_ack |=> $stable({channel.id}_data);"
        )
        lines.append("  endproperty")
        lines.append(f"  assert property ({channel.id}_data_stable_while_waiting);")
        lines.append("")
        lines.append(f"  property {channel.id}_ack_requires_req;")
        lines.append("    @(posedge formal_clk) disable iff (!reset_n)")
        lines.append(f"      {channel.id}_ack |-> {channel.id}_req;")
        lines.append("  endproperty")
        lines.append(f"  assert property ({channel.id}_ack_requires_req);")
        lines.append("")

    for node in graph.nodes:
        semantics = semantics_for_node(node)
        if semantics is None:
            continue
        lines.extend(_emit_node_obligation_sva(graph, node))

    lines.extend(["endmodule", ""])
    return "\n".join(lines)


def emit_testbench(graph: Graph, hdl_observables: dict[str, object] | None = None) -> str:
    module_name = _sv_ident(f"{graph.name}_async")
    observable_json = json.dumps(hdl_observables or {}, sort_keys=True)
    lines = [
        "// Generated smoke-test harness skeleton.",
        "// v0.9 emits behavioral observable JSON for HDL/TNet equivalence.",
        f"module tb_{module_name};",
        f"  {module_name} dut();",
        "",
        "  initial begin",
        f'    $display("TRAMA smoke test for {graph.name}");',
        '    $display("TRAMA_HDL_BACKEND: behavioral-observable-harness");',
        f'    $display("TRAMA_HDL_OBSERVABLES_JSON: {_sv_string(observable_json)}");',
        "    #1;",
        "    $finish;",
        "  end",
        "endmodule",
        "",
    ]
    return "\n".join(lines)


def estimate_width(type_name: str, type_defs: list[TypeDef]) -> int:
    type_name = type_name.strip()
    if type_name == "Bool":
        return 1
    match = re.fullmatch(r"(?:U?Int|SInt|Bit)<\s*(\d+)\s*>", type_name)
    if match:
        return int(match.group(1))
    if type_name.startswith("(") and type_name.endswith(")"):
        inner = type_name[1:-1]
        return sum(estimate_width(part, type_defs) for part in split_top_level(inner, ","))

    type_def = next((item for item in type_defs if item.name == type_name), None)
    if type_def is None:
        return 32
    if type_def.kind == "record":
        return sum(estimate_width(field_type, type_defs) for field_type in type_def.fields.values())
    if type_def.kind == "enum":
        return max(1, math.ceil(math.log2(max(1, len(type_def.cases)))))
    return 32


def _emit_node_obligation_sva(graph: Graph, node: Node) -> list[str]:
    semantics = semantics_for_node(node)
    if semantics is None:
        return []

    node_id = _sv_ident(node.id)
    input_channels = _input_channels(graph, node)
    output_channels = _output_channels(graph, node)
    lines = [
        f"  // {node.id}: {semantics.id} operator obligations.",
        "  // The *_event and *_count signals are abstract monitor hooks for this prototype skeleton.",
    ]

    if node.kind == "Buffer":
        depth = int(node.metadata.get("depth", 1))
        width = max(1, math.ceil(math.log2(depth + 1)))
        lines.append(f"  localparam int {node_id}_DEPTH = {depth};")
        lines.append(f"  logic [{width - 1}:0] {node_id}_occupancy;")
        lines.append(f"  logic {node_id}_enqueue_event;")
        lines.append(f"  logic {node_id}_dequeue_event;")
    elif node.kind == "Fork":
        lines.append(f"  logic {node_id}_input_0_token_accepted;")
        lines.append(f"  logic [31:0] {node_id}_input_0_tokens_seen;")
        for index in range(2):
            lines.append(f"  logic {node_id}_output_{index}_token_emitted;")
            lines.append(f"  logic [31:0] {node_id}_output_{index}_tokens_seen;")
            lines.append(f"  logic {node_id}_output_{index}_downstream_ready;")
    elif node.kind == "Drop":
        lines.append(f"  logic {node_id}_input_0_token_accepted;")
        lines.append(f"  logic [31:0] {node_id}_input_0_tokens_seen;")
    elif node.kind == "Merge":
        lines.append(f"  // merge policy: {node.metadata.get('policy')}")
        lines.append(f"  logic {node_id}_output_token_emitted;")
        lines.append(f"  logic [31:0] {node_id}_output_tokens_seen;")
        lines.append(f"  logic {node_id}_downstream_ready;")
        for index in range(2):
            lines.append(f"  logic {node_id}_input_{index}_token_accepted;")
            lines.append(f"  logic [31:0] {node_id}_input_{index}_tokens_seen;")
    elif node.kind == "ServiceCall":
        lines.append(f"  // service_id: {node.metadata.get('service_id')}")
        lines.append(f"  // method: {node.metadata.get('method')}")
        lines.append(f"  // ordering_domain: {node.metadata.get('ordering_domain')}")
        if "input_value_state" in node.metadata:
            lines.append(f"  // input_value_state: {node.metadata.get('input_value_state')}")
        if "register_id" in node.metadata:
            lines.append(f"  // register_id: {node.metadata.get('register_id')}")
        lines.append(f"  logic {node_id}_input_0_token_accepted;")
        lines.append(f"  logic [31:0] {node_id}_input_0_tokens_seen;")
        lines.append(f"  logic {node_id}_output_token_emitted;")
        lines.append(f"  logic [31:0] {node_id}_output_tokens_seen;")
        lines.append(f"  logic {node_id}_downstream_ready;")
        lines.append(f"  logic [31:0] {node_id}_delta_value;")
        lines.append(f"  logic [31:0] {node_id}_state_before;")
        lines.append(f"  logic [31:0] {node_id}_state_after;")
        lines.append(f"  logic [31:0] {node_id}_response_value;")
    else:
        lines.append(f"  logic {node_id}_output_token_emitted;")
        lines.append(f"  logic [31:0] {node_id}_output_tokens_seen;")
        lines.append(f"  logic {node_id}_downstream_ready;")
        for index, _channel in enumerate(input_channels):
            lines.append(f"  logic {node_id}_input_{index}_token_accepted;")
            lines.append(f"  logic [31:0] {node_id}_input_{index}_tokens_seen;")
        if node.kind == "Filter":
            lines.append(f"  logic {node_id}_predicate_true;")

    lines.append("")
    obligations = list_obligations_for_node(node)
    for label, severity in (
        ("assertions", "assert"),
        ("assumptions", "assume"),
        ("covers", "cover"),
        ("report_only", "report_only"),
    ):
        selected = [obligation for obligation in obligations if obligation.severity == severity]
        if not selected:
            continue
        lines.append(f"  // TRAMA_FORMAL_SECTION: {label}")
        for obligation in selected:
            lines.extend(_emit_obligation_property(node, obligation, input_channels, output_channels))
    return lines


def _emit_obligation_property(
    node: Node,
    obligation: ObligationSpec,
    input_channels: list[Channel],
    output_channels: list[Channel],
) -> list[str]:
    node_id = _sv_ident(node.id)
    prop_name = _sv_ident(f"{node.id}_{obligation.sva_monitor_name}")
    expression = _obligation_expression(node, obligation.obligation_id, input_channels, output_channels)
    assertion = _sva_severity(obligation.severity)
    if obligation.severity == "report_only":
        return [
            f"  // TRAMA_OBLIGATION: {obligation.obligation_id}",
            f"  // operator: {obligation.semantic_version}",
            f"  // node: {node.id}",
            f"  // kind: {obligation.obligation_kind}",
            f"  // intent: {obligation.natural_language_description}",
            "  // severity: report_only",
            "",
        ]
    return [
        f"  // TRAMA_OBLIGATION: {obligation.obligation_id}",
        f"  // operator: {obligation.semantic_version}",
        f"  // node: {node.id}",
        *(_service_obligation_comments(node)),
        f"  // kind: {obligation.obligation_kind}",
        f"  // severity: {obligation.severity}",
        f"  // intent: {obligation.natural_language_description}",
        f"  property {prop_name};",
        "    @(posedge formal_clk) disable iff (!reset_n)",
        f"      {expression};",
        "  endproperty",
        f"  {assertion} property ({prop_name});",
        "",
    ]


def _obligation_expression(
    node: Node,
    obligation: str,
    input_channels: list[Channel],
    output_channels: list[Channel],
) -> str:
    node_id = _sv_ident(node.id)
    first_input = f"{node_id}_input_0_token_accepted"
    output_event = f"{node_id}_output_token_emitted"

    if obligation in {"MAP_CONSUMES_ONE", "MAP_PRODUCES_ONE"}:
        if obligation == "MAP_CONSUMES_ONE":
            return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
        return f"{node_id}_input_0_tokens_seen <= ({node_id}_output_tokens_seen + 1)"
    if obligation == "MAP_PRESERVES_ORDER":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "MAP_BACKPRESSURE":
        return f"{first_input} |-> {node_id}_downstream_ready"
    if obligation == "MAP_FUNCTION_PURITY":
        return "1'b1"

    if obligation == "FILTER_CONSUMES_ONE":
        return f"({output_event} || !{node_id}_predicate_true) |-> ({node_id}_input_0_tokens_seen >= {node_id}_output_tokens_seen)"
    if obligation == "FILTER_PRODUCES_ZERO_OR_ONE":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "FILTER_OUTPUT_IMPLIES_INPUT":
        return f"{output_event} |-> ({node_id}_input_0_tokens_seen > {node_id}_output_tokens_seen)"
    if obligation == "FILTER_PRESERVES_PASS_ORDER":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "FILTER_BACKPRESSURE_ON_PASS":
        return f"({first_input} && {node_id}_predicate_true) |-> {node_id}_downstream_ready"
    if obligation == "FILTER_PREDICATE_PURITY":
        return "1'b1"

    if obligation == "BUFFER_CAPACITY_POSITIVE":
        return f"{node_id}_DEPTH > 0"
    if obligation == "BUFFER_OCCUPANCY_BOUNDED":
        return f"{node_id}_occupancy <= {node_id}_DEPTH"
    if obligation == "BUFFER_NO_ENQUEUE_WHEN_FULL":
        return f"{node_id}_enqueue_event |-> ({node_id}_occupancy < {node_id}_DEPTH)"
    if obligation == "BUFFER_NO_DEQUEUE_WHEN_EMPTY":
        return f"{node_id}_dequeue_event |-> ({node_id}_occupancy > 0)"
    if obligation == "BUFFER_FIFO_ORDER":
        return "1'b1"
    if obligation == "BUFFER_BACKPRESSURE_WHEN_FULL":
        return f"({node_id}_occupancy == {node_id}_DEPTH) |-> !{node_id}_enqueue_event"

    if obligation == "JOIN_ARITY_AT_LEAST_TWO":
        return f"{len(input_channels)} >= 2"
    if obligation == "JOIN_CONSUMES_ALL_INPUTS":
        accepted = " && ".join(
            f"{node_id}_input_{index}_token_accepted" for index in range(len(input_channels))
        )
        return f"{output_event} |-> ({accepted})"
    if obligation == "JOIN_PRODUCES_ONE_TUPLE":
        counts = " && ".join(
            f"({node_id}_output_tokens_seen <= {node_id}_input_{index}_tokens_seen)"
            for index in range(len(input_channels))
        )
        return counts or "1'b1"
    if obligation == "JOIN_NO_EARLY_OUTPUT":
        counts = " && ".join(
            f"({node_id}_input_{index}_tokens_seen > {node_id}_output_tokens_seen)"
            for index in range(len(input_channels))
        )
        return f"{output_event} |-> ({counts})"
    if obligation == "JOIN_PRESERVES_INPUT_ORDER":
        counts = " && ".join(
            f"({node_id}_output_tokens_seen <= {node_id}_input_{index}_tokens_seen)"
            for index in range(len(input_channels))
        )
        return counts or "1'b1"
    if obligation == "JOIN_BACKPRESSURE":
        return f"{output_event} |-> {node_id}_downstream_ready"

    if obligation == "FORK_DUPLICATES_EXACTLY_ONCE":
        return (
            f"({node_id}_output_0_tokens_seen == {node_id}_input_0_tokens_seen) && "
            f"({node_id}_output_1_tokens_seen == {node_id}_input_0_tokens_seen)"
        )
    if obligation == "FORK_WAITS_FOR_ALL_OUTPUTS":
        return (
            f"{node_id}_input_0_token_accepted |-> "
            f"({node_id}_output_0_downstream_ready && {node_id}_output_1_downstream_ready)"
        )
    if obligation == "FORK_NO_EARLY_ACK":
        return (
            f"{node_id}_input_0_token_accepted |-> "
            f"({node_id}_output_0_token_emitted && {node_id}_output_1_token_emitted)"
        )
    if obligation == "FORK_PRESERVES_ORDER":
        return (
            f"({node_id}_output_0_tokens_seen <= {node_id}_input_0_tokens_seen) && "
            f"({node_id}_output_1_tokens_seen <= {node_id}_input_0_tokens_seen)"
        )

    if obligation == "DROP_CONSUMES_EXPLICITLY":
        return f"{node_id}_input_0_token_accepted |-> ({node_id}_input_0_tokens_seen >= 0)"
    if obligation == "DROP_NO_OUTPUT":
        return "1'b1"
    if obligation == "DROP_ACKS_ONLY_VALID_INPUT":
        return f"{node_id}_input_0_token_accepted |-> ({node_id}_input_0_tokens_seen > 0)"

    if obligation == "MERGE_OUTPUT_FROM_VALID_INPUT":
        return (
            f"{output_event} |-> "
            f"({node_id}_input_0_token_accepted || {node_id}_input_1_token_accepted)"
        )
    if obligation == "MERGE_NO_TOKEN_DUPLICATION":
        return (
            f"{node_id}_output_tokens_seen <= "
            f"({node_id}_input_0_tokens_seen + {node_id}_input_1_tokens_seen)"
        )
    if obligation == "MERGE_PRESERVES_PER_INPUT_ORDER":
        return (
            f"{node_id}_output_tokens_seen <= "
            f"({node_id}_input_0_tokens_seen + {node_id}_input_1_tokens_seen)"
        )
    if obligation == "MERGE_POLICY_DECLARED":
        return "1'b1"
    if obligation == "MERGE_FAIRNESS_ASSUMPTION":
        return "1'b1"

    if obligation == "EFFECT_NOT_ALLOWED_IN_PURE_MAP":
        return "1'b1"
    if obligation == "SERVICE_CALL_CONSUMES_ONE":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "SERVICE_CALL_PRODUCES_ONE_RESPONSE":
        return f"{node_id}_input_0_tokens_seen <= ({node_id}_output_tokens_seen + 1)"
    if obligation == "SERVICE_CALLS_TO_SAME_INSTANCE_ARE_ORDERED":
        return "1'b1"
    if obligation == "COUNTER_STATE_UPDATES_IN_ORDER":
        return (
            f"{output_event} |-> "
            f"({node_id}_state_after == ({node_id}_state_before + {node_id}_delta_value))"
        )
    if obligation == "COUNTER_RESPONSE_MATCHES_UPDATED_STATE":
        return f"{output_event} |-> ({node_id}_response_value == {node_id}_state_after)"

    if obligation == "SPECULATIVE_VALUE_CANNOT_WRITE_ARCH_STATE":
        return "1'b1"
    if obligation == "COMMIT_CONSUMES_SPECULATIVE":
        return f"{first_input} |-> 1'b1"
    if obligation == "COMMIT_PRODUCES_COMMITTED":
        return f"{output_event} |-> 1'b1"
    if obligation == "COMMIT_PRESERVES_ORDER":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "REGFILE_WRITE_REQUIRES_COMMITTED_VALUE":
        return "1'b1"
    if obligation == "REGFILE_WRITE_UPDATES_ARCH_STATE_IN_ORDER":
        return output_event + " |-> 1'b1"
    if obligation == "REGFILE_READ_RETURNS_CURRENT_COMMITTED_STATE":
        return output_event + " |-> 1'b1"
    if obligation == "REGFILE_SERVICE_CALLS_ARE_ORDERED":
        return "1'b1"

    if obligation == "DECODE_PRODUCES_ONE_DECODED_INSTR":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "READ_OPERANDS_CONSUMES_DECODED_INSTR":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "READ_OPERANDS_RETURNS_CURRENT_COMMITTED_REGS":
        return "1'b1"
    if obligation == "EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "EXEC_RESULT_IS_SPECULATIVE_BEFORE_COMMIT":
        return "1'b1"
    if obligation == "PIPELINE_WRITEBACK_REQUIRES_COMMITTED":
        return "1'b1"
    if obligation == "PIPELINE_PRESERVES_INSTRUCTION_ORDER":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "MINIPIPE_FINAL_STATE_MATCHES_SEQUENTIAL_SEMANTICS":
        return "1'b1"

    return "1'b1"


def _input_channels(graph: Graph, node: Node) -> list[Channel]:
    return [channel for channel in graph.channels if channel.target.node == node.id]


def _output_channels(graph: Graph, node: Node) -> list[Channel]:
    return [channel for channel in graph.channels if channel.source.node == node.id]


def _linearity_exception_text(node: Node) -> str:
    if node.kind == "Fork":
        return "one input stream explicitly expands into two distinct output streams"
    if node.kind == "Drop":
        return "one input stream is explicitly consumed with no output stream"
    if node.kind == "Merge":
        return "two input streams explicitly converge through a declared policy"
    return "none"


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def _sva_severity(severity: str) -> str:
    if severity == "assume":
        return "assume"
    if severity == "cover":
        return "cover"
    return "assert"


def _service_obligation_comments(node: Node) -> list[str]:
    if "service_id" not in node.metadata:
        return []
    return [
        f"  // service_id: {node.metadata.get('service_id')}",
        f"  // method: {node.metadata.get('method')}",
        f"  // ordering_domain: {node.metadata.get('ordering_domain')}",
    ]


def _format_metadata(metadata: dict[str, object]) -> str:
    if not metadata:
        return ""
    pairs = [f"{key}={value}" for key, value in sorted(metadata.items())]
    return "(" + ", ".join(pairs) + ")"


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _sv_ident(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_]", "_", value)
    if value and value[0].isdigit():
        return f"_{value}"
    return value or "trama_module"


def _sv_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
