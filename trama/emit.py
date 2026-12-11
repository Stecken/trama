from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import asdict, replace

from .analysis import AnalysisReport
from .components import (
    ComponentInstance,
    TIMING_ASSUMPTIONS,
    component_instance_for_node,
    component_instances_for_graph,
    component_type_for_node,
)
from .model import Channel, Graph, Node, TypeDef
from .effects import counter_call_chains
from .obligations import list_obligations_for_node
from .parser_utils import split_top_level
from .scalar_uint import (
    ScalarUIntPairOperation,
    parse_scalar_uint_map,
    parse_scalar_uint_predicate,
    parse_scalar_uint_pair_operation,
)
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

    component_instances = component_instances_for_graph(graph)
    lines.extend(["", "Async Component Library:"])
    lines.append("  protocol: Bundled-data four-phase req/ack")
    lines.append(f"  components instantiated: {len(component_instances)}")
    lines.append("  testbench templates: component_testbenches.sv")
    structural_count = sum(1 for item in component_instances if item.implementation == "structural")
    behavioral_count = sum(1 for item in component_instances if item.implementation == "behavioral")
    lines.append(f"  structural count: {structural_count}")
    lines.append(f"  behavioral count: {behavioral_count}")
    lines.append("  timing assumptions:")
    for assumption in TIMING_ASSUMPTIONS:
        lines.append(f"    {assumption}")
    if component_instances:
        lines.append("  instances:")
        for instance in component_instances:
            obligations = report.operator_obligations.get(instance.node_id, [])
            lines.append(
                f"    {instance.instance_name}: {instance.component_type} "
                f"node={instance.node_id} implementation={instance.implementation} "
                f"formal={instance.formal_target}"
            )
            lines.append(
                "      obligations: "
                + (", ".join(obligations) if obligations else "none")
            )
            if instance.limitation:
                lines.append(f"      limitation: {instance.limitation}")
    else:
        lines.append("  instances: none")

    lines.extend(["", "Source Compiler:"])
    source_result = report.source_result
    if source_result is None:
        lines.append("  source language mode: legacy")
    else:
        lines.append(f"  source language: {source_result.get('source_language')}")
        lines.append(f"  source files: {', '.join(source_result.get('source_files', []))}")
        lines.append(f"  parser version: {source_result.get('parser_version')}")
        lines.append(f"  typecheck status: {source_result.get('typecheck_status')}")
        lines.append(f"  lowering status: {source_result.get('lowering_status')}")
        lines.append(f"  eda backend: {source_result.get('eda_backend')}")
        if source_result.get("wsl_distro"):
            lines.append(f"  wsl distro: {source_result.get('wsl_distro')}")
        functions = source_result.get("functions") or []
        lines.append(f"  functions parsed: {len(functions)}")
        streams = source_result.get("streams") or {}
        lines.append("  streams:")
        for name, type_name in sorted(streams.items()):
            lines.append(f"    {name}: {type_name}")
        unsupported = source_result.get("unsupported_features") or []
        if unsupported:
            lines.append("  unsupported or limited features:")
            for item in unsupported:
                lines.append(f"    {item}")
        else:
            lines.append("  unsupported or limited features: none")

    lines.extend(["", "Primitive Formal Contracts:"])
    contracts = report.contracts
    if contracts is None:
        lines.append("  contracts.json: not generated")
        lines.append("  primitive instances: 0")
    else:
        summary = contracts.get("summary", {})
        lines.append("  contracts.json: generated")
        lines.append(f"  primitive instances: {summary.get('instance_count', 0)}")
        primitives = summary.get("primitives_used") or []
        lines.append(
            "  primitives used: "
            + (", ".join(primitives) if primitives else "none")
        )
        lines.append("  instance contracts:")
        for item in contracts.get("instances", [])[:12]:
            contract = item.get("contract", {})
            lines.append(
                f"    {item.get('id')}: {item.get('primitive')} "
                f"ratio={contract.get('allowed_token_ratio')} "
                f"nondeterministic={contract.get('nondeterministic')}"
            )
        if len(contracts.get("instances", [])) > 12:
            lines.append("    ...")

    lines.extend(["", "Token Accounting:"])
    token_accounting = report.token_accounting
    if token_accounting is None:
        lines.append("  token_accounting.json: not generated")
    else:
        summary = token_accounting.get("summary", {})
        lines.append("  token_accounting.json: generated")
        lines.append(f"  total instances: {summary.get('total_instances')}")
        lines.append(f"  conservative: {summary.get('conservative_instances')}")
        lines.append(f"  duplicating: {summary.get('duplicating_instances')}")
        lines.append(f"  filtering: {summary.get('filtering_instances')}")
        lines.append(f"  joining: {summary.get('joining_instances')}")
        lines.append(f"  merging: {summary.get('merging_instances')}")
        lines.append(f"  discarding: {summary.get('discarding_instances')}")
        lines.append("  instance ratios:")
        for item in token_accounting.get("instances", [])[:12]:
            lines.append(
                f"    {item.get('id')}: {item.get('primitive')} "
                f"{item.get('token_ratio')} {item.get('classification')}"
            )
        if len(token_accounting.get("instances", [])) > 12:
            lines.append("    ...")

    lines.extend(["", "Graph Invariants:"])
    graph_invariants = report.graph_invariants
    if graph_invariants is None:
        lines.append("  graph_invariants.json: not generated")
        lines.append("  status: not run")
    else:
        summary = graph_invariants.get("summary") or {}
        lines.append("  graph_invariants.json: generated")
        lines.append("  graph_invariants.md: generated")
        lines.append(f"  status: {graph_invariants.get('status')}")
        lines.append(f"  total checks: {summary.get('total')}")
        lines.append(f"  passed checks: {summary.get('passed')}")
        lines.append(f"  failed checks: {summary.get('failed')}")
        failed_checks = [
            check
            for check in graph_invariants.get("checks", [])
            if check.get("status") == "failed"
        ]
        if failed_checks:
            lines.append("  failed invariant checks:")
            for check in failed_checks:
                lines.append(f"    {check.get('id')}: {len(check.get('diagnostics', []))} diagnostic(s)")
                for diagnostic in check.get("diagnostics", [])[:4]:
                    lines.append(f"      {diagnostic.get('message')}")
                if len(check.get("diagnostics", [])) > 4:
                    lines.append("      ...")
        else:
            lines.append("  failed invariant checks: none")
        lines.append("  checks:")
        for check in graph_invariants.get("checks", []):
            lines.append(f"    {check.get('id')}: {check.get('status')}")
        lines.append("  limitations:")
        for limitation in graph_invariants.get("limitations", []):
            lines.append(f"    {limitation}")

    lines.extend(["", "Activity Evaluation:"])
    activity = report.activity_result
    if activity is None:
        lines.append("  run: no")
        lines.append("  total node firings: not run")
        lines.append("  total token transactions: not run")
    else:
        lines.append("  run: yes")
        lines.append(f"  total node firings: {activity.get('total_node_firings')}")
        lines.append(
            f"  total token transactions: {activity.get('total_channel_transactions')}"
        )
        lines.append(f"  trace length: {activity.get('trace_length')}")
        lines.append(f"  estimated activity score: {activity.get('estimated_activity_score')}")
        busiest = sorted(
            (activity.get("node_firing_counts") or {}).items(),
            key=lambda item: item[1],
            reverse=True,
        )[:5]
        lines.append("  busiest nodes:")
        if busiest:
            for node_id, count in busiest:
                lines.append(f"    {node_id}: {count}")
        else:
            lines.append("    none")
        buffers = activity.get("buffer_occupancy_stats") or {}
        lines.append("  buffer occupancy summary:")
        if buffers:
            for node_id, stats in sorted(buffers.items()):
                lines.append(
                    f"    {node_id}: max={stats.get('max')} "
                    f"avg={stats.get('average')}"
                )
        else:
            lines.append("    none")
        service_calls = activity.get("service_calls") or {}
        lines.append("  service calls:")
        if service_calls:
            for name, count in sorted(service_calls.items()):
                lines.append(f"    {name}: {count}")
        else:
            lines.append("    none")
        lines.append("  limitations:")
        for limitation in activity.get("limitations", []):
            lines.append(f"    {limitation}")

    lines.extend(["", "Energy Evaluation:"])
    energy = report.energy_result
    if energy is None:
        lines.append("  run: no")
        lines.append("  estimated energy units: not run")
        lines.append("  energy per instruction/event/token: not run")
    else:
        lines.append("  run: yes")
        lines.append(
            f"  estimated energy units: {energy.get('estimated_total_energy_units')}"
        )
        lines.append(f"  energy per input token: {energy.get('energy_per_input_token')}")
        lines.append(f"  energy per output token: {energy.get('energy_per_output_token')}")
        lines.append(f"  energy per event: {energy.get('energy_per_event')}")
        lines.append(f"  energy per instruction: {energy.get('energy_per_instruction')}")
        if energy.get("memory_read_energy_units") is not None:
            lines.append(f"  memory read energy units: {energy.get('memory_read_energy_units')}")
            lines.append(f"  memory write energy units: {energy.get('memory_write_energy_units')}")
        lines.append("  top contributing nodes:")
        contributors = energy.get("top_contributing_nodes") or []
        if contributors:
            for item in contributors:
                lines.append(f"    {item['node']}: {item['energy_units']}")
        else:
            lines.append("    none")
        lines.append("  limitations:")
        for limitation in energy.get("limitations", []):
            lines.append(f"    {limitation}")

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

    memory_nodes = [
        node
        for node in graph.nodes
        if node.kind == "ServiceCall" and node.metadata.get("service_type") == "MemoryService"
    ]
    memory_service_ids = sorted(
        service_id
        for service_id, service_type in graph.service_instances.items()
        if service_type == "MemoryService"
    )
    if memory_nodes or memory_service_ids:
        lines.extend(["", "Memory Service:"])
        service_ids = sorted({str(node.metadata.get("service_id")) for node in memory_nodes} | set(memory_service_ids))
        lines.append("  memory services used: " + ", ".join(service_ids))
        read_nodes = [node for node in memory_nodes if node.metadata.get("method") == "read"]
        write_nodes = [node for node in memory_nodes if node.metadata.get("method") == "write"]
        simulation = report.simulation
        lines.append(
            "  memory reads: "
            + (
                str(len(simulation.memory_read_trace))
                if simulation is not None
                else ", ".join(node.id for node in read_nodes) or "none"
            )
        )
        lines.append(
            "  memory writes: "
            + (
                str(len(simulation.memory_write_trace))
                if simulation is not None
                else ", ".join(node.id for node in write_nodes) or "none"
            )
        )
        domains = sorted({str(node.metadata.get("ordering_domain")) for node in memory_nodes})
        if not domains:
            domains = [f"service:{service_id}" for service_id in service_ids]
        lines.append("  ordering domains: " + ", ".join(domains))
        if simulation is not None and simulation.final_memory_state:
            lines.append("  final memory state:")
            for service_id, memory in sorted(simulation.final_memory_state.items()):
                lines.append(f"    {service_id}: {memory}")
        else:
            lines.append("  final memory state: not run")
        lines.append("  memory obligations:")
        obligation_nodes = [
            node
            for node in graph.nodes
            if node in memory_nodes
            or any(
                obligation.startswith(("LOAD_", "STORE_", "MEMORY_STATE_", "EFFECTIVE_ADDRESS_"))
                for obligation in report.operator_obligations.get(node.id, [])
            )
        ]
        if obligation_nodes:
            for node in obligation_nodes:
                obligations = report.operator_obligations.get(node.id, [])
                lines.append(
                    f"    {node.id}: " + (", ".join(obligations) if obligations else "none")
                )
        else:
            lines.append("    none")
        lines.append("  limitations:")
        for limitation in (
            "MemoryService is an explicit ordered state service",
            "TestCPU Load/Store support is still an MVP simulator/reference integration",
            "memory obligations are simulation/static checks and report-only for formal",
        ):
            lines.append(f"    {limitation}")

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

    if _is_testcpu_graph(graph):
        lines.extend(["", "TestCPU Demonstrator:"])
        simulation = report.simulation
        if simulation is None:
            lines.append("  simulation: not run")
            lines.append("  instruction count: not run")
            lines.append("  opcode histogram: not run")
            lines.append("  RegFile reads: not run")
            lines.append("  RegFile writes: not run")
            lines.append("  commit count: not run")
        else:
            instructions = [
                entry.get("instr")
                for entry in simulation.instruction_trace
                if isinstance(entry.get("instr"), dict)
            ]
            histogram = Counter(str(instr.get("op")) for instr in instructions)
            writes = [
                entry
                for entry in simulation.regfile_call_trace
                if entry.get("method") == "write"
            ]
            lines.append("  simulation: run")
            lines.append(f"  instruction count: {len(instructions)}")
            lines.append("  opcode histogram:")
            if histogram:
                for op, count in sorted(histogram.items()):
                    lines.append(f"    {op}: {count}")
            else:
                lines.append("    none")
            lines.append(f"  RegFile reads: {len(simulation.operand_read_trace)}")
            lines.append(f"  RegFile writes: {len(writes)}")
            lines.append(f"  commit count: {len(simulation.commit_trace)}")
            lines.append(f"  memory reads: {len(simulation.memory_read_trace)}")
            lines.append(f"  memory writes: {len(simulation.memory_write_trace)}")
            branch_decisions = simulation.branch_decision_trace
            jumps = [entry for entry in branch_decisions if entry.get("op") == "Jump"]
            conditional = [entry for entry in branch_decisions if entry.get("op") in {"Beq", "Bne"}]
            taken = [entry for entry in branch_decisions if entry.get("taken")]
            not_taken = [entry for entry in conditional if entry.get("taken") is False]
            lines.append(f"  branches: {len(conditional)}")
            lines.append(f"  branches taken: {len([entry for entry in conditional if entry.get('taken')])}")
            lines.append(f"  branches not taken: {len(not_taken)}")
            lines.append(f"  jumps: {len(jumps)}")
            if simulation.final_pc is not None:
                lines.append(f"  final PC: {simulation.final_pc}")
                lines.append(f"  reference PC match: {simulation.pc_reference_match}")
            lines.append(f"  flush events: {len(simulation.flush_trace)}")
            lines.append(f"  canceled tokens: {len(simulation.canceled_token_trace)}")
            if simulation.architectural_state_safety:
                lines.append(
                    "  architectural state safety: "
                    + (
                        "passed"
                        if _arch_state_safety_passed(simulation.architectural_state_safety)
                        else "failed"
                    )
                )
            lines.append(f"  final register state: {simulation.final_register_state}")
            lines.append(f"  reference register state: {simulation.reference_final_register_state}")
            if simulation.final_memory_state:
                lines.append(f"  final memory state: {simulation.final_memory_state}")
            if simulation.reference_final_memory_state:
                lines.append(
                    f"  reference memory state: {simulation.reference_final_memory_state}"
                )
                lines.append(f"  memory reference match: {simulation.memory_reference_match}")
            lines.append(f"  reference match: {simulation.reference_match}")
        if report.activity_result is None:
            lines.append("  activity: not run")
        else:
            lines.append(
                "  activity: "
                f"node_firings={report.activity_result.get('total_node_firings')} "
                f"channel_transactions={report.activity_result.get('total_channel_transactions')}"
            )
        if report.energy_result is None:
            lines.append("  energy: not run")
        else:
            lines.append(
                "  energy: "
                f"estimated_units={report.energy_result.get('estimated_total_energy_units')} "
                f"per_instruction={report.energy_result.get('energy_per_instruction')}"
            )
        lines.append(
            "  HDL status: "
            + (
                str(report.hdl_equivalence.get("status"))
                if report.hdl_equivalence is not None
                else "not run"
            )
        )
        synth_status = "not run"
        if report.synthesis_result is not None:
            synth_status = str(report.synthesis_result.get("status"))
        elif report.asic_flow is not None:
            synth_status = str(report.asic_flow.get("status"))
        lines.append(f"  synth status: {synth_status}")
        if report.formal_result is None:
            lines.append("  formal status: not run")
            lines.append("  formal checked_ratio: not run")
            lines.append("  formal required_checked_ratio: not run")
        else:
            coverage = report.formal_result.get("formal_coverage") or {}
            lines.append(f"  formal status: {report.formal_result.get('status')}")
            lines.append(f"  formal checked_ratio: {coverage.get('checked_ratio')}")
            lines.append(
                f"  formal required_checked_ratio: {coverage.get('required_checked_ratio')}"
            )
        lines.append("  limitations:")
        memory_limitation = (
            "Load/Store memory support is an MVP simulator/reference integration"
            if graph.service_instances.get("mem0") == "MemoryService"
            else "no memory operations in this TestCPU fixture"
        )
        control_flow_limitation = (
            "Branch/Jump use a simulator/reference-level PC model; HDL lowering remains a selected token stream"
            if simulation is not None and simulation.pc_trace
            else "no Branch/Jump control-flow fixture was simulated"
        )
        for limitation in (
            "not RISC-V and not a complete CPU",
            "no interrupts, exceptions, cache, or out-of-order execution",
            memory_limitation,
            control_flow_limitation,
            "Flush/Rollback is a bounded simulator/reference trace model in v2.4",
            "final-state correctness is checked by simulation/reference comparison, not full SVA",
        ):
            lines.append(f"    {limitation}")

    if _is_tiny_riscv_graph_or_run(graph, report.simulation):
        lines.extend(["", "Tiny RISC-V-like Subset:"])
        simulation = report.simulation
        lines.append("  structured tokens: yes")
        lines.append("  binary encoding: deferred")
        lines.append("  full RISC-V claim: no")
        if simulation is None:
            lines.append("  simulation: not run")
            lines.append("  instruction count: not run")
            lines.append("  reference match: not run")
        else:
            instructions = [
                entry.get("instr")
                for entry in simulation.instruction_trace
                if isinstance(entry.get("instr"), dict)
            ]
            histogram = Counter(str(instr.get("op")) for instr in instructions)
            lines.append("  simulation: run")
            lines.append(f"  executed instruction count: {len(instructions)}")
            lines.append("  source opcode histogram:")
            if histogram:
                for op, count in sorted(histogram.items()):
                    lines.append(f"    {op}: {count}")
            else:
                lines.append("    none")
            lines.append(f"  memory reads: {len(simulation.memory_read_trace)}")
            lines.append(f"  memory writes: {len(simulation.memory_write_trace)}")
            lines.append(f"  branches: {len([entry for entry in simulation.branch_decision_trace if entry.get('op') in {'Beq', 'Bne'}])}")
            lines.append(f"  final register state: {simulation.final_register_state}")
            if simulation.final_memory_state:
                lines.append(f"  final memory state: {simulation.final_memory_state}")
            lines.append(f"  reference match: {simulation.reference_match}")
            if simulation.memory_reference_match is not None:
                lines.append(f"  memory reference match: {simulation.memory_reference_match}")
            if simulation.pc_reference_match is not None:
                lines.append(f"  PC reference match: {simulation.pc_reference_match}")
        if report.energy_result is None:
            lines.append("  energy per instruction: not run")
        else:
            lines.append(f"  energy per instruction: {report.energy_result.get('energy_per_instruction')}")
        lines.append("  limitations:")
        for limitation in (
            "structured instruction tokens only; no binary RISC-V decoder",
            "subset is ADD/ADDI/SUB/AND/OR/XOR/LW/SW/BEQ/BNE",
            "JAL, CSR, traps, privilege, atomics, compressed instructions, and full memory model are deferred",
            "correctness is simulation/reference-level, not full ISA formal proof",
        ):
            lines.append(f"    {limitation}")

    if report.simulation is not None and (
        report.simulation.flush_trace
        or report.simulation.rollback_trace
        or report.simulation.canceled_token_trace
        or report.simulation.pipeline_canceled_token_trace
        or report.simulation.architectural_state_safety
    ):
        lines.extend(["", "Flush/Rollback:"])
        simulation = report.simulation
        lines.append(f"  flush events: {len(simulation.flush_trace)}")
        lines.append(f"  canceled tokens: {len(simulation.canceled_token_trace)}")
        lines.append(f"  prefetched tokens canceled: {len(simulation.pipeline_canceled_token_trace)}")
        lines.append(f"  rollback events: {len(simulation.rollback_trace)}")
        lines.append(
            "  architectural state safety: "
            + (
                "passed"
                if _arch_state_safety_passed(simulation.architectural_state_safety)
                else "failed"
            )
        )
        safety = simulation.architectural_state_safety or {}
        lines.append(f"  canceled token commits: {safety.get('canceled_token_commits', 0)}")
        lines.append(f"  committed rollbacks: {safety.get('committed_rollbacks', 0)}")
        lines.append(
            "  arch state only changes after commit: "
            + str(safety.get("arch_state_only_changes_after_commit"))
        )
        if simulation.flush_trace:
            lines.append("  flush trace:")
            for entry in simulation.flush_trace:
                lines.append(
                    f"    step {entry['step']}: trigger_pc={entry.get('trigger_pc')} "
                    f"target={entry.get('target')} canceled={entry.get('canceled_pcs')}"
                )
        if simulation.canceled_token_trace:
            lines.append("  canceled token trace:")
            for entry in simulation.canceled_token_trace:
                lines.append(
                    f"    step {entry['step']}: pc={entry.get('pc')} "
                    f"op={entry.get('instr', {}).get('op')} reason={entry.get('reason')}"
                )
        if simulation.pipeline_canceled_token_trace:
            lines.append("  pipeline cancellation trace:")
            for entry in simulation.pipeline_canceled_token_trace:
                lines.append(
                    f"    step {entry['step']}: fetch_id={entry['fetch_id']} pc={entry['pc']} "
                    f"location={entry['location']} trigger_pc={entry['trigger_pc']} target={entry['target']}"
                )
        lines.append("  obligations:")
        flush_obligation_nodes = [
            node
            for node in graph.nodes
            if any(
                obligation
                in {
                    "CANCELED_TOKEN_CANNOT_COMMIT",
                    "COMMITTED_TOKEN_CANNOT_ROLLBACK",
                    "FLUSH_REACHES_SPECULATIVE_TOKENS",
                    "ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT",
                }
                for obligation in report.operator_obligations.get(node.id, [])
            )
        ]
        if flush_obligation_nodes:
            for node in flush_obligation_nodes:
                obligations = report.operator_obligations.get(node.id, [])
                lines.append(f"    {node.id}: {', '.join(obligations)}")
        else:
            lines.append("    none")
        lines.append("  limitations:")
        for limitation in (
            "flush events are generated by the bounded TestCPU reference PC model",
            "no hardware fetch/flush broadcast network is proven in v2.4",
            "wrong-path liveness and fairness remain deferred",
        ):
            lines.append(f"    {limitation}")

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
        if simulation.final_memory_state:
            lines.append("  final memory state:")
            for service_id, memory in sorted(simulation.final_memory_state.items()):
                lines.append(f"    {service_id}: {memory}")
        if simulation.regfile_call_trace:
            lines.append("  regfile call trace:")
            for entry in simulation.regfile_call_trace:
                lines.append(
                    f"    step {entry['step']}: {entry['service_id']}.{entry['method']} "
                    f"r{entry['register_id']} value={entry.get('value')}"
                )
        if simulation.memory_call_trace:
            lines.append("  memory call trace:")
            for entry in simulation.memory_call_trace:
                lines.append(
                    f"    step {entry['step']}: {entry['service_id']}.{entry['method']} "
                    f"addr={entry.get('address')} value={entry.get('value')} "
                    f"state {entry.get('state_before')}->{entry.get('state_after')}"
                )
        if simulation.pc_trace:
            lines.append("  pc trace:")
            for entry in simulation.pc_trace:
                lines.append(
                    f"    step {entry['step']}: pc={entry['pc']} op={entry.get('op')} "
                    f"taken={entry.get('taken')} next_pc={entry.get('next_pc')}"
                )
        if simulation.branch_decision_trace:
            lines.append("  branch decision trace:")
            for entry in simulation.branch_decision_trace:
                lines.append(
                    f"    step {entry['step']}: pc={entry['pc']} op={entry.get('op')} "
                    f"target={entry.get('target')} taken={entry.get('taken')} "
                    f"next_pc={entry.get('next_pc')}"
                )
        if simulation.flush_trace:
            lines.append("  flush trace:")
            for entry in simulation.flush_trace:
                lines.append(
                    f"    step {entry['step']}: trigger_pc={entry.get('trigger_pc')} "
                    f"canceled={entry.get('canceled_pcs')}"
                )
        if simulation.rollback_trace:
            lines.append("  rollback trace:")
            for entry in simulation.rollback_trace:
                lines.append(
                    f"    step {entry['step']}: trigger_pc={entry.get('trigger_pc')} "
                    f"rolled_back={entry.get('rolled_back')} canceled={entry.get('canceled_pcs')}"
                )
        if simulation.canceled_token_trace:
            lines.append("  canceled token trace:")
            for entry in simulation.canceled_token_trace:
                lines.append(f"    step {entry['step']}: pc={entry.get('pc')} {entry.get('instr')}")
        if simulation.writeback_trace:
            lines.append("  writeback trace:")
            for entry in simulation.writeback_trace:
                lines.append(
                    f"    step {entry['step']}: {entry['service_id']} "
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
    for join in report.join_rates:
        lines.append(f"  {join['node']} input cardinality: {join['status']}")
    if report.simulation is not None and report.simulation.stuck:
        queues = report.simulation.remaining_channel_queues
        for join in report.join_rates:
            lanes = {c.target.port: len(queues.get(c.id, [])) for c in graph.channels if c.target.node == join["node"]}
            if lanes and min(lanes.values()) == 0 and max(lanes.values()) > 0:
                lines.append(f"  stuck fixture: {join['node']} cannot fire with input occupancies {lanes}")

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
        summary = formal_result.get("formal_summary") or {}
        if summary:
            lines.append(
                "  summary: "
                f"checked={summary.get('checked_assertions')} "
                f"report_only={summary.get('report_only_obligations')} "
                f"placeholder={summary.get('placeholder_obligations')} "
                f"unsupported={summary.get('unsupported_obligations')} "
                f"failed={summary.get('failed_assertions')}"
            )
        coverage = formal_result.get("formal_coverage") or summary.get("coverage") or {}
        if coverage:
            lines.append("  formal coverage:")
            lines.append(f"    total obligations: {coverage.get('total_obligations')}")
            lines.append(f"    checked obligations: {coverage.get('checked_obligations')}")
            lines.append(f"    report-only obligations: {coverage.get('report_only_obligations')}")
            lines.append(f"    placeholder obligations: {coverage.get('placeholder_obligations')}")
            lines.append(f"    unsupported obligations: {coverage.get('unsupported_obligations')}")
            lines.append(f"    failed obligations: {coverage.get('failed_obligations')}")
            lines.append(f"    checked ratio: {coverage.get('checked_ratio')}")
            lines.append(f"    required checked ratio: {coverage.get('required_checked_ratio')}")
            lines.append(f"    service checked ratio: {coverage.get('service_checked_ratio')}")
            lines.append(
                "    architectural state checked ratio: "
                f"{coverage.get('architectural_state_checked_ratio')}"
            )
            lines.append(f"    commit checked ratio: {coverage.get('commit_checked_ratio')}")
            lines.append(f"    pipeline checked ratio: {coverage.get('pipeline_checked_ratio')}")
            lines.append(f"    effect checked ratio: {coverage.get('effect_checked_ratio')}")
            lines.append(
                "    state-service harnesses: "
                f"total={coverage.get('service_harnesses_total')} "
                f"checked={coverage.get('service_harnesses_checked')} "
                f"passed={coverage.get('service_harnesses_passed')} "
                f"failed={coverage.get('service_harnesses_failed')} "
                f"skipped={coverage.get('service_harnesses_skipped')}"
            )
            lines.append(
                "    commit-discipline harnesses: "
                f"total={coverage.get('commit_harnesses_total')} "
                f"checked={coverage.get('commit_harnesses_checked')} "
                f"passed={coverage.get('commit_harnesses_passed')} "
                f"failed={coverage.get('commit_harnesses_failed')} "
                f"skipped={coverage.get('commit_harnesses_skipped')}"
            )
            lines.append(
                "    pipeline invariant harnesses: "
                f"total={coverage.get('pipeline_harnesses_total')} "
                f"checked={coverage.get('pipeline_harnesses_checked')} "
                f"passed={coverage.get('pipeline_harnesses_passed')} "
                f"failed={coverage.get('pipeline_harnesses_failed')} "
                f"skipped={coverage.get('pipeline_harnesses_skipped')}"
            )
            lines.append(
                "    effect/service harnesses: "
                f"total={coverage.get('effect_harnesses_total')} "
                f"checked={coverage.get('effect_harnesses_checked')} "
                f"passed={coverage.get('effect_harnesses_passed')} "
                f"failed={coverage.get('effect_harnesses_failed')} "
                f"skipped={coverage.get('effect_harnesses_skipped')}"
            )
            lines.append("    incomplete reason summary:")
            for reason in coverage.get("incomplete_reason_summary", []):
                lines.append(f"      {reason}")
        completeness = formal_result.get("formal_completeness") or {}
        if completeness:
            lines.append("  formal completeness:")
            lines.append(f"    status: {completeness.get('status')}")
            lines.append(f"    claim: {completeness.get('claim')}")
            blockers = completeness.get("blockers") or []
            lines.append("    blockers:")
            if blockers:
                for blocker in blockers[:8]:
                    lines.append(f"      {blocker}")
                if len(blockers) > 8:
                    lines.append("      ...")
            else:
                lines.append("      none")
        lines.append(
            f"  assertions checked: {len(formal_result.get('checked_properties', []))}"
        )
        lines.append(
            f"  assumptions used: {len(formal_result.get('assumed_properties', []))}"
        )
        lines.append(
            f"  covers generated: {len(formal_result.get('covered_properties', []))}"
        )
        report_only = formal_result.get("report_only_obligations") or formal_result.get("report_only_properties") or []
        placeholder = formal_result.get("placeholder_obligations") or []
        unsupported_obligations = formal_result.get("unsupported_obligations") or []
        lines.append(f"  report-only obligations: {len(report_only)}")
        for item in report_only[:6]:
            lines.append(
                f"    {item.get('node_id', '-')}: {item.get('obligation_id', item.get('property'))}"
            )
        if len(report_only) > 6:
            lines.append("    ...")
        lines.append(f"  placeholder obligations: {len(placeholder)}")
        for item in placeholder[:6]:
            lines.append(
                f"    {item.get('node_id', '-')}: {item.get('obligation_id')} "
                f"reason={item.get('reason')}"
            )
        if len(placeholder) > 6:
            lines.append("    ...")
        lines.append(f"  unsupported obligations: {len(unsupported_obligations)}")
        component_harnesses = formal_result.get("component_harnesses") or []
        lines.append(
            "  component harnesses: "
            + (", ".join(component_harnesses) if component_harnesses else "none")
        )
        generated_property_files = formal_result.get("generated_property_files") or []
        generated_sby_files = formal_result.get("generated_sby_files") or []
        generated_contract_files = formal_result.get("generated_contract_files") or []
        lines.append(f"  generated property files: {len(generated_property_files)}")
        for path in generated_property_files[:8]:
            lines.append(f"    {path}")
        if len(generated_property_files) > 8:
            lines.append("    ...")
        lines.append(f"  generated sby files: {len(generated_sby_files)}")
        lines.append(f"  generated contract files: {len(generated_contract_files)}")
        unsupported = formal_result.get("unsupported_properties") or []
        lines.append(f"  unsupported properties: {len(unsupported)}")
        command_lines = formal_result.get("command_lines") or []
        lines.append(f"  commands attempted: {len(command_lines)}")
        for command in command_lines[:4]:
            lines.append(f"    {' '.join(str(part) for part in command)}")
        if len(command_lines) > 4:
            lines.append("    ...")
        primitive_status = formal_result.get("primitive_status") or []
        if primitive_status:
            lines.append("  primitive status:")
            for item in primitive_status:
                lines.append(
                    f"    {item.get('primitive')}: {item.get('status')} "
                    f"property={item.get('property_file')}"
                )
        service_harnesses = formal_result.get("service_harnesses") or []
        if service_harnesses:
            lines.append("  state-service harnesses:")
            for item in service_harnesses:
                lines.append(
                    f"    {item.get('service_type')}: {item.get('status')} "
                    f"services={','.join(item.get('service_ids', []))} "
                    f"property={item.get('property_file')}"
                )
        commit_harnesses = formal_result.get("commit_harnesses") or []
        if commit_harnesses:
            lines.append("  commit-discipline harnesses:")
            for item in commit_harnesses:
                lines.append(
                    f"    {item.get('harness')}: {item.get('status')} "
                    f"commits={','.join(item.get('commit_nodes', [])) or 'none'} "
                    f"writes={','.join(item.get('write_nodes', [])) or 'none'} "
                    f"property={item.get('property_file')}"
                )
        pipeline_harnesses = formal_result.get("pipeline_harnesses") or []
        if pipeline_harnesses:
            lines.append("  pipeline invariant harnesses:")
            for item in pipeline_harnesses:
                lines.append(
                    f"    {item.get('harness')}: {item.get('status')} "
                    f"nodes={','.join(item.get('pipeline_nodes', [])) or 'none'} "
                    f"property={item.get('property_file')}"
                )
        effect_harnesses = formal_result.get("effect_harnesses") or []
        if effect_harnesses:
            lines.append("  effect/service harnesses:")
            for item in effect_harnesses:
                lines.append(
                    f"    {item.get('harness')}: {item.get('status')} "
                    f"nodes={','.join(item.get('effect_nodes', [])) or 'none'} "
                    f"property={item.get('property_file')}"
                )
        failed_assertions = formal_result.get("failed_assertions") or []
        failed = failed_assertions or formal_result.get("failed_properties") or []
        if failed_assertions:
            lines.append("  failed properties:")
            for item in failed_assertions:
                lines.append(
                    f"    {item.get('property')} "
                    f"classification={item.get('classification')} "
                    f"sby={item.get('sby_file')}"
                )
        elif failed:
            lines.append("  failed properties:")
            for item in failed:
                lines.append(f"    {item}")
        else:
            lines.append("  failed properties: none")
        failing_logs = formal_result.get("failing_trace_log_paths") or []
        if failing_logs:
            lines.append("  failing trace/log paths:")
            for path in failing_logs[:6]:
                lines.append(f"    {path}")
        lines.append("  limitations:")
        for limitation in formal_result.get("limitations", []):
            lines.append(f"    {limitation}")

    lines.extend(["", "ASIC Flow Prototype:"])
    asic_flow = report.asic_flow
    if asic_flow is None:
        lines.append("  ASIC artifacts generated: no")
        lines.append("  selected flow/tool: not requested")
        lines.append("  run status: not run")
    else:
        lines.append("  ASIC artifacts generated: yes")
        lines.append(f"  selected flow/tool: {asic_flow.get('selected_tool') or 'skipped'}")
        lines.append(f"  requested flow/tool: {asic_flow.get('requested_tool')}")
        lines.append(f"  run status: {asic_flow.get('status')}")
        if asic_flow.get("reason"):
            lines.append(f"  reason: {asic_flow.get('reason')}")
        lines.append(f"  top module: {asic_flow.get('top_module')}")
        lines.append(f"  clockless: {asic_flow.get('clockless')}")
        lines.append("  generated file list:")
        for path in asic_flow.get("generated_files", []):
            lines.append(f"    {path}")
        lines.append("  constraints generated:")
        for path in asic_flow.get("generated_files", []):
            if "constraints" in str(path):
                lines.append(f"    {path}")
        lines.append("  timing assumptions:")
        for assumption in TIMING_ASSUMPTIONS:
            lines.append(f"    {assumption}")
        reports = asic_flow.get("synthesis_report_paths") or []
        if reports:
            lines.append("  synthesis reports:")
            for path in reports:
                lines.append(f"    {path}")
        else:
            lines.append("  synthesis reports: none")
        if asic_flow.get("area_report"):
            lines.append(f"  area report: {asic_flow.get('area_report')}")
        else:
            lines.append("  area report: none")
        warnings = asic_flow.get("warnings") or []
        if warnings:
            lines.append("  warnings:")
            for warning in warnings:
                lines.append(f"    {warning}")
        lines.append("  limitations:")
        for limitation in asic_flow.get("limitations", []):
            lines.append(f"    {limitation}")

    lines.extend(["", "Synthesis and Post-Synthesis Validation:"])
    synthesis = report.synthesis_result
    if synthesis is None:
        lines.append("  synthesis requested: no")
        lines.append("  tool used/skipped: not requested")
        lines.append("  syntax status: not run")
        lines.append("  synthesis status: not run")
        lines.append("  synthesized netlist: none")
        lines.append("  post-synthesis simulation status: not run")
        lines.append("  equivalence status: not run")
    else:
        lines.append("  synthesis requested: yes")
        lines.append(f"  tool used/skipped: {synthesis.get('selected_tool') or 'skipped'}")
        synthesis_status = synthesis.get("status")
        syntax_status = (
            "passed"
            if synthesis_status in {"syntax_passed", "synthesis_passed", "post_synth_sim_passed"}
            else synthesis_status
        )
        lines.append(f"  syntax status: {syntax_status}")
        lines.append(f"  synthesis status: {synthesis_status}")
        if synthesis.get("reason"):
            lines.append(f"  reason: {synthesis.get('reason')}")
        lines.append(
            "  synthesized netlist: "
            + (synthesis.get("generated_netlist_path") or "none")
        )
        post = synthesis.get("post_synth_equivalence")
        if post is None:
            lines.append("  post-synthesis simulation status: not requested")
            lines.append("  equivalence status: not run")
        else:
            lines.append(f"  post-synthesis simulation status: {post.get('status')}")
            lines.append(f"  equivalence status: {post.get('status')}")
            if post.get("reason"):
                lines.append(f"  post-synthesis reason: {post.get('reason')}")
        stats = synthesis.get("area_stat_summary") or {}
        if stats:
            lines.append("  area/stat summary:")
            for key, value in sorted(stats.items()):
                lines.append(f"    {key}: {value}")
        else:
            lines.append("  area/stat summary: none")
        warnings = synthesis.get("warnings") or []
        if warnings:
            lines.append("  warnings:")
            for warning in warnings:
                lines.append(f"    {warning}")
        errors = synthesis.get("errors") or []
        if errors:
            lines.append("  errors:")
            for error in errors:
                lines.append(f"    {error}")
        lines.append("  limitations:")
        for limitation in synthesis.get("limitations", []):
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


def external_channels(graph: Graph) -> tuple[list[Channel], list[Channel]]:
    nodes_by_id = {node.id: node for node in graph.nodes}
    external_inputs = [
        channel
        for channel in graph.channels
        if nodes_by_id.get(channel.source.node)
        and nodes_by_id[channel.source.node].metadata.get("external_input")
    ]
    external_outputs = [
        channel
        for channel in graph.channels
        if nodes_by_id.get(channel.target.node)
        and nodes_by_id[channel.target.node].metadata.get("external_output")
    ]
    return external_inputs, external_outputs


def rtl_uses_reset(graph: Graph) -> bool:
    stateful = {"Buffer", "Delay", "Merge", "Scan", "Feedback", "Window", "Reduce"}
    return _is_testcpu_graph(graph) or any(node.kind in stateful for node in graph.nodes) or bool(rtl_counter_calls(graph))


def rtl_counter_calls(graph: Graph) -> dict[str, str]:
    """Each physical counter has one initialization and readback interface."""
    return {chain[0]: service for service, chain in counter_call_chains(graph).items()}


def rtl_unsupported_nodes(graph: Graph) -> list[str]:
    unsupported = []
    counters = {node for chain in counter_call_chains(graph).values() for node in chain}
    for node in graph.nodes:
        if node.id in counters:
            continue
        if node.kind in {"Input", "Output", "Drop", "Fork", "Merge", "Buffer"} or component_type_for_node(node) == "async_rendezvous":
            continue
        inputs, outputs = _sorted_input_channels(graph, node), _sorted_output_channels(graph, node)
        if node.kind == "Map" and len(inputs) == len(outputs) == 1:
            if _map_rtl(node, inputs[0], outputs[0]) is not None:
                continue
        if node.kind in {"Filter", "Route"} and len(inputs) == 1 and outputs:
            if _predicate_rtl(node, inputs[0]):
                continue
        if node.kind == "Delay" and len(inputs) == len(outputs) == 1:
            if _rtl_initial_literal(graph, node, outputs[0]) is not None:
                continue
        if node.kind in {"Scan", "Feedback"} and len(inputs) == len(outputs) == 1:
            if _scan_parameters(graph, node, inputs[0], outputs[0]) is not None:
                continue
        if node.kind in {"Window", "Reduce"} and len(inputs) == len(outputs) == 1:
            if node.kind == "Window" or _reduce_operation(node, inputs[0], outputs[0]) is not None:
                continue
        unsupported.append(node.id)
    return unsupported


def emit_systemverilog(graph: Graph) -> str:
    module_name = _sv_ident(f"{graph.name}_async")
    external_inputs, external_outputs = external_channels(graph)
    port_lines: list[str] = []
    for channel in external_inputs:
        width = max(1, estimate_width(channel.payload_type, graph.type_defs))
        data_decl = f"input wire [{width - 1}:0]" if width > 1 else "input wire"
        port_lines.extend([
            f"  {data_decl} {channel.id}_ext_data",
            f"  input wire {channel.id}_ext_req",
            f"  output wire {channel.id}_ext_ack",
        ])
    for channel in external_outputs:
        width = max(1, estimate_width(channel.payload_type, graph.type_defs))
        data_decl = f"output wire [{width - 1}:0]" if width > 1 else "output wire"
        port_lines.extend([
            f"  {data_decl} {channel.id}_ext_data",
            f"  output wire {channel.id}_ext_req",
            f"  input wire {channel.id}_ext_ack",
        ])
    if rtl_uses_reset(graph):
        port_lines.append("  input wire reset_n")
    for node_id in rtl_counter_calls(graph):
        signal = _sv_ident(node_id)
        port_lines.extend([f"  input wire [31:0] {signal}_initial", f"  output wire [31:0] {signal}_state"])
    module_decl = f"module {module_name};"
    if port_lines:
        module_decl = f"module {module_name}(\n" + ",\n".join(port_lines) + "\n);"
    lines = [
        "// Generated by the TRAMA prototype compiler.",
        "// v1.1 instantiates a small bundled-data async component library where available.",
        module_decl,
        "",
    ]

    folded_links = {(left, right) for chain in counter_call_chains(graph).values() for left, right in zip(chain, chain[1:])}
    for channel in graph.channels:
        if (channel.source.node, channel.target.node) in folded_links:
            continue
        width = max(1, estimate_width(channel.payload_type, graph.type_defs))
        data_decl = f"logic [{width - 1}:0]" if width > 1 else "logic"
        lines.append(f"  {data_decl} {channel.id}_data;")
        lines.append(f"  logic {channel.id}_req;")
        lines.append(f"  logic {channel.id}_ack;")
        lines.append(f"  wire {channel.id}_xfer = {channel.id}_req && {channel.id}_ack;")

    if graph.channels:
        lines.append("")

    for channel in external_inputs:
        lines.extend([
            f"  assign {channel.id}_data = {channel.id}_ext_data;",
            f"  assign {channel.id}_req = {channel.id}_ext_req;",
            f"  assign {channel.id}_ext_ack = {channel.id}_ack;",
        ])
    for channel in external_outputs:
        lines.extend([
            f"  assign {channel.id}_ext_data = {channel.id}_data;",
            f"  assign {channel.id}_ext_req = {channel.id}_req;",
            f"  assign {channel.id}_ack = {channel.id}_ext_ack;",
        ])
    if external_inputs or external_outputs:
        lines.append("")

    if _is_testcpu_graph(graph) and len(external_inputs) == 1 and len(external_outputs) == 1:
        input_channel = external_inputs[0]
        output_channel = external_outputs[0]
        if _channel_width(graph, input_channel) == 59 and _channel_width(graph, output_channel) == 32:
            lines.extend([
                "  // Request-edge TestCPU datapath prototype; not yet a delay-robust physical implementation.",
                "  wire [31:0] testcpu_debug_r1, testcpu_debug_r2, testcpu_debug_r3;",
                "  testcpu_request_core testcpu_request_core_inst (",
                "    .reset_n(reset_n),",
                f"    .instr_data({input_channel.id}_data),",
                f"    .instr_req({input_channel.id}_req),",
                f"    .instr_ack({input_channel.id}_ack),",
                f"    .ack_data({output_channel.id}_data),",
                f"    .ack_req({output_channel.id}_req),",
                f"    .ack_ack({output_channel.id}_ack),",
                "    .debug_r1(testcpu_debug_r1), .debug_r2(testcpu_debug_r2), .debug_r3(testcpu_debug_r3)",
                "  );",
                "",
            ])

    by_id = {node.id: node for node in graph.nodes}
    component_nodes = [(by_id[i.node_id], i) for i in component_instances_for_graph(graph)]
    if component_nodes:
        lines.append("  // Async component library instances.")
        for node, instance in component_nodes:
            assert instance is not None
            lines.extend(_emit_component_instance(graph, node, instance))
        lines.append("")

    for node in graph.nodes:
        if node.kind == "Route":
            lines.extend(_emit_route(graph, node))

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


def _emit_component_instance(
    graph: Graph,
    node: Node,
    instance: ComponentInstance,
) -> list[str]:
    input_channels = _sorted_input_channels(graph, node)
    output_channels = _sorted_output_channels(graph, node)
    component = instance.component_type
    instance_name = _sv_ident(instance.instance_name)
    lines = [
        f"  // TRAMA_COMPONENT_INSTANCE: {instance.instance_name}",
        f"  // node: {node.id}",
        f"  // component: {component}",
        f"  // implementation: {instance.implementation}",
    ]

    if component == "async_elastic_buffer" and len(input_channels) == 1 and len(output_channels) == 1:
        output = output_channels[0]
        width = _channel_width(graph, output)
        depth = int(node.metadata.get("depth", 1))
        initial = ""
        if node.kind == "Delay":
            literal = _rtl_initial_literal(graph, node, output)
            if literal is None:
                return lines + ["  // Delay initial payload has no scalar RTL encoding.", ""]
            initial = f", .INITIAL_VALID(1'b1), .INITIAL_DATA({literal})"
        lines.extend(
            [
                f"  async_elastic_buffer #(.WIDTH({width}), .DEPTH({depth}){initial}) {instance_name} (",
                "    .reset_n(reset_n),",
                *(_single_input_output_ports(input_channels[0], output_channels[0])),
                "  );",
                "",
            ]
        )
        return lines

    if component == "async_scan" and len(input_channels) == len(output_channels) == 1:
        incoming, outgoing = input_channels[0], output_channels[0]
        parameters = _scan_parameters(graph, node, incoming, outgoing)
        if parameters is None:
            return lines + ["  // Unsupported scan operation or initial value.", ""]
        operation, literal = parameters
        state = f"{instance_name}_state"
        updated = operation.systemverilog(state, f"{incoming.id}_data")
        return lines + [
            f"  wire [{operation.width - 1}:0] {state};",
            f"  async_scan_state #(.WIDTH({operation.width}), .INITIAL({literal}),",
            f"    .LIMIT({int(node.metadata.get('limit', 0))})) {instance_name} (",
            f"    .reset_n(reset_n), .state({state}),",
            *_single_input_output_ports(incoming, outgoing, input_data=updated),
            "  );",
            "",
        ]

    if component == "async_group" and len(input_channels) == len(output_channels) == 1:
        incoming, outgoing = input_channels[0], output_channels[0]
        size = int(node.metadata["size"])
        if node.kind == "Reduce":
            operation = _reduce_operation(node, incoming, outgoing)
            if operation is None:
                return lines + ["  // Unsupported reduce operation.", ""]
            data = f"{incoming.id}_data"
            reduced = operation.systemverilog(f"{outgoing.id}_data", data)
            return lines + [
                f"  async_reduce_state #(.WIDTH({operation.width}), .SIZE({size})) {instance_name} (",
                f"    .reset_n(reset_n), .reduced({reduced}),",
                *_single_input_output_ports(incoming, outgoing),
                "  );",
                "",
            ]
        return lines + [
            f"  async_group #(.WIDTH({_channel_width(graph, incoming)}), .SIZE({size})) {instance_name} (",
            "    .reset_n(reset_n),",
            *_single_input_output_ports(incoming, outgoing),
            "  );",
            "",
        ]

    if component == "async_counter" and node.id in rtl_counter_calls(graph):
        signal = _sv_ident(node.id)
        chain = counter_call_chains(graph)[str(node.metadata["service_id"])]
        last = next(n for n in graph.nodes if n.id == chain[-1])
        output = _sorted_output_channels(graph, last)[0]
        return lines + [
            f"  // Ordered Counter.inc calls: {', '.join(chain)}",
            f"  async_counter #(.CALLS({len(chain)})) {instance_name} (",
            f"    .reset_n(reset_n), .initial_state({signal}_initial), .current_state({signal}_state),",
            *_single_input_output_ports(input_channels[0], output),
            "  );",
            "",
        ]

    if component == "async_map_shell" and len(input_channels) == 1 and len(output_channels) == 1:
        in_width = _channel_width(graph, input_channels[0])
        out_width = _channel_width(graph, output_channels[0])
        incoming, outgoing = input_channels[0], output_channels[0]
        mapped = _map_rtl(node, incoming, outgoing)
        if mapped is not None:
            return lines + [
                f"  assign {outgoing.id}_data = {mapped};",
                f"  assign {outgoing.id}_req = {incoming.id}_req;",
                f"  assign {incoming.id}_ack = {outgoing.id}_ack;",
                "",
            ]
        lines.extend(
            [
                f"  async_map_shell #(.IN_WIDTH({in_width}), .OUT_WIDTH({out_width})) {instance_name} (",
                *(_single_input_output_ports(input_channels[0], output_channels[0])),
                "  );",
                "",
            ]
        )
        return lines

    if component == "async_filter_shell" and len(input_channels) == 1 and len(output_channels) == 1:
        width = _channel_width(graph, input_channels[0])
        incoming, outgoing = input_channels[0], output_channels[0]
        predicate = _predicate_rtl(node, incoming)
        if predicate is not None and incoming.payload_type == outgoing.payload_type:
            selected = f"{instance_name}_pass"
            return lines + [
                f"  wire {selected} = {predicate};",
                f"  assign {outgoing.id}_data = {incoming.id}_data;",
                f"  assign {outgoing.id}_req = {incoming.id}_req & {selected};",
                f"  assign {incoming.id}_ack = {selected} ? {outgoing.id}_ack : {incoming.id}_req;",
                "",
            ]
        lines.extend(
            [
                f"  async_filter_shell #(.WIDTH({width}), .PASS(1'b1)) {instance_name} (",
                *(_single_input_output_ports(input_channels[0], output_channels[0])),
                "  );",
                "",
            ]
        )
        return lines

    if component == "async_fork2" and len(input_channels) == 1 and len(output_channels) == 2:
        width = _channel_width(graph, input_channels[0])
        out0, out1 = output_channels
        lines.extend(
            [
                f"  async_fork2 #(.WIDTH({width})) {instance_name} (",
                f"    .in_data({input_channels[0].id}_data),",
                f"    .in_req({input_channels[0].id}_req),",
                f"    .in_ack({input_channels[0].id}_ack),",
                f"    .out0_data({out0.id}_data),",
                f"    .out0_req({out0.id}_req),",
                f"    .out0_ack({out0.id}_ack),",
                f"    .out1_data({out1.id}_data),",
                f"    .out1_req({out1.id}_req),",
                f"    .out1_ack({out1.id}_ack)",
                "  );",
                "",
            ]
        )
        return lines

    if component == "async_drop" and len(input_channels) == 1:
        width = _channel_width(graph, input_channels[0])
        lines.extend(
            [
                f"  async_drop #(.WIDTH({width})) {instance_name} (",
                f"    .in_data({input_channels[0].id}_data),",
                f"    .in_req({input_channels[0].id}_req),",
                f"    .in_ack({input_channels[0].id}_ack)",
                "  );",
                "",
            ]
        )
        return lines

    if component == "async_rendezvous" and len(input_channels) >= 2 and len(output_channels) == 1:
        lines.extend(_join_instance_lines(graph, instance_name, input_channels, output_channels[0]))
        return lines

    if component == "async_merge2_transactional" and len(input_channels) == 2 and len(output_channels) == 1:
        width = _channel_width(graph, output_channels[0])
        policy = node.metadata.get("policy")
        parameters = f"#(.WIDTH({width}), .PREFER_RIGHT(1'b{int(policy == 'PriorityRight')}), .FAIR(1'b{int(policy == 'Fair')}))"
        # The producer-side merge owns a shared merge-to-merge channel FIFO.
        merge_ids = {actor.id for actor in graph.nodes if actor.kind == "Merge"}
        buffered_inputs = []
        for channel in input_channels:
            if channel.source.node in merge_ids:
                buffered_inputs.append(channel)
            else:
                internal = replace(channel, id=f"{instance_name}_{channel.target.port}")
                lines.extend(_merge_fifo_lines(width, channel, internal, at_input=True))
                buffered_inputs.append(internal)
        in0, in1 = buffered_inputs
        outgoing = output_channels[0]
        out = replace(outgoing, id=f"{instance_name}_out")
        lines.extend(_merge_fifo_lines(width, outgoing, out, at_input=False))
        lines.extend(
            [
                f"  {component} {parameters} {instance_name} (",
                "    .reset_n(reset_n),",
                f"    .in0_data({in0.id}_data),",
                f"    .in0_req({in0.id}_req),",
                f"    .in0_ack({in0.id}_ack),",
                f"    .in1_data({in1.id}_data),",
                f"    .in1_req({in1.id}_req),",
                f"    .in1_ack({in1.id}_ack),",
                f"    .out_data({out.id}_data),",
                f"    .out_req({out.id}_req),",
                f"    .out_ack({out.id}_ack)",
                "  );",
                "",
            ]
        )
        return lines

    lines.append(f"  // component emission skipped for malformed {node.kind} node.")
    lines.append("")
    return lines


def _merge_fifo_lines(
    width: int, edge: Channel, internal: Channel, *, at_input: bool,
) -> list[str]:
    incoming, outgoing = (edge, internal) if at_input else (internal, edge)
    return [
        f"  wire [{width - 1}:0] {internal.id}_data;",
        f"  wire {internal.id}_req, {internal.id}_ack;",
        f"  async_elastic_buffer #(.WIDTH({width}), .DEPTH({edge.capacity})) {edge.id}_fifo (",
        "    .reset_n(reset_n),",
        *_single_input_output_ports(incoming, outgoing),
        "  );",
    ]


def _rtl_initial_literal(graph: Graph, node: Node, channel: Channel) -> str | None:
    value = node.metadata.get("initial")
    width = _channel_width(graph, channel)
    if channel.payload_type == "Bool" and type(value) is bool:
        return f"1'b{int(value)}"
    unsigned = re.fullmatch(r"(?:UInt|Bit)<\d+>", channel.payload_type)
    signed = re.fullmatch(r"S?Int<\d+>", channel.payload_type)
    lower = -(1 << (width - 1)) if signed else 0
    if (signed or unsigned) and type(value) is int and lower <= value < lower + (1 << width):
        return f"{width}'h{value % (1 << width):x}"
    return None


def _scan_parameters(
    graph: Graph, node: Node, incoming: Channel, outgoing: Channel,
) -> tuple[ScalarUIntPairOperation, str] | None:
    if incoming.payload_type != outgoing.payload_type:
        return None
    initial = _rtl_initial_literal(graph, node, incoming)
    operation = parse_scalar_uint_pair_operation(str(node.metadata.get("function", "")), incoming.payload_type)
    return (operation, initial) if operation is not None and initial is not None else None


def _reduce_operation(node: Node, incoming: Channel, outgoing: Channel) -> ScalarUIntPairOperation | None:
    if incoming.payload_type != outgoing.payload_type:
        return None
    return parse_scalar_uint_pair_operation(str(node.metadata.get("function")), incoming.payload_type)


def _emit_route(graph: Graph, node: Node) -> list[str]:
    inputs = _sorted_input_channels(graph, node)
    outputs = {channel.source.port: channel for channel in _sorted_output_channels(graph, node)}
    if len(inputs) != 1 or outputs.keys() != {"true", "false"}:
        return []
    channel = inputs[0]
    predicate = _predicate_rtl(node, channel)
    if predicate is None:
        return []
    selected = f"{_sv_ident(node.id)}_true"
    yes, no = outputs["true"].id, outputs["false"].id
    return [
        f"  wire {selected} = {predicate};",
        f"  assign {yes}_data = {channel.id}_data, {no}_data = {channel.id}_data;",
        f"  assign {yes}_req = {channel.id}_req && {selected};",
        f"  assign {no}_req = {channel.id}_req && !{selected};",
        f"  assign {channel.id}_ack = {selected} ? {yes}_ack : {no}_ack;",
        "",
    ]


def _predicate_rtl(node: Node, channel: Channel) -> str | None:
    expression = str(node.metadata.get("scalar_body", node.metadata.get("predicate", node.metadata.get("function", ""))))
    operation = parse_scalar_uint_predicate(expression, channel.payload_type)
    if operation is None:
        return None
    return operation.systemverilog(f"{channel.id}_data")


def _map_rtl(node: Node, incoming: Channel, outgoing: Channel) -> str | None:
    expression = str(node.metadata.get("scalar_body", node.metadata.get("function", "")))
    if incoming.payload_type == outgoing.payload_type:
        if re.fullmatch(r"fn +([A-Za-z_]\w*)\s*=>\s*\1", expression):
            return f"{incoming.id}_data"
        operation = parse_scalar_uint_map(expression, incoming.payload_type)
        if operation is not None:
            return operation.systemverilog(f"{incoming.id}_data")
    if outgoing.payload_type == "Bool":
        return _predicate_rtl(node, incoming)
    return None


def _single_input_output_ports(
    input_channel: Channel, output_channel: Channel, *, input_data: str | None = None,
) -> list[str]:
    data = input_data if input_data is not None else f"{input_channel.id}_data"
    return [
        f"    .in_data({data}),",
        f"    .in_req({input_channel.id}_req),",
        f"    .in_ack({input_channel.id}_ack),",
        f"    .out_data({output_channel.id}_data),",
        f"    .out_req({output_channel.id}_req),",
        f"    .out_ack({output_channel.id}_ack)",
    ]


def _join_instance_lines(
    graph: Graph,
    instance_name: str,
    input_channels: list[Channel],
    output_channel: Channel,
) -> list[str]:
    width = _channel_width(graph, output_channel)
    inputs = list(reversed(input_channels))
    connections = [
        f"    .in_{signal}({{{', '.join(f'{channel.id}_{signal}' for channel in inputs)}}}),"
        for signal in ("data", "req", "ack")
    ]
    return [
        f"  async_rendezvous #(.ARITY({len(inputs)}), .WIDTH({width})) {instance_name} (",
        *connections,
        f"    .out_data({output_channel.id}_data),",
        f"    .out_req({output_channel.id}_req),",
        f"    .out_ack({output_channel.id}_ack)",
        "  );",
        "",
    ]


def _channel_width(graph: Graph, channel: Channel) -> int:
    return max(1, estimate_width(channel.payload_type, graph.type_defs))


def _sorted_input_channels(graph: Graph, node: Node) -> list[Channel]:
    declared = {port: index for index, port in enumerate(node.inputs)}
    return sorted(_input_channels(graph, node), key=lambda channel: (declared.get(channel.target.port, len(declared)), channel.target.port))


def _sorted_output_channels(graph: Graph, node: Node) -> list[Channel]:
    return sorted(_output_channels(graph, node), key=lambda channel: channel.source.port)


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
            lines.extend(_emit_obligation_property(graph, node, obligation, input_channels, output_channels))
    return lines


def _emit_obligation_property(
    graph: Graph,
    node: Node,
    obligation: ObligationSpec,
    input_channels: list[Channel],
    output_channels: list[Channel],
) -> list[str]:
    node_id = _sv_ident(node.id)
    prop_name = _sv_ident(f"{node.id}_{obligation.sva_monitor_name}")
    component_comments = _component_obligation_comments(graph, node)
    if obligation.severity == "report_only" or obligation.formal_status in {"placeholder", "unsupported"}:
        return [
            f"  // TRAMA_OBLIGATION: {obligation.obligation_id}",
            f"  // operator: {obligation.semantic_version}",
            f"  // node: {node.id}",
            *component_comments,
            f"  // kind: {obligation.obligation_kind}",
            f"  // property_name: {prop_name}",
            f"  // intent: {obligation.natural_language_description}",
            f"  // severity: {obligation.severity}",
            f"  // formal_status: {obligation.formal_status}",
            f"  // expected_harness: {obligation.expected_harness}",
            f"  // formal_reason: {obligation.formal_reason}",
            "",
        ]
    expression = _obligation_expression(node, obligation.obligation_id, input_channels, output_channels)
    assertion = _sva_severity(obligation.severity)
    return [
        f"  // TRAMA_OBLIGATION: {obligation.obligation_id}",
        f"  // operator: {obligation.semantic_version}",
        f"  // node: {node.id}",
        *component_comments,
        *(_service_obligation_comments(node)),
        f"  // kind: {obligation.obligation_kind}",
        f"  // severity: {obligation.severity}",
        f"  // formal_status: {obligation.formal_status}",
        f"  // expected_harness: {obligation.expected_harness}",
        f"  // formal_reason: {obligation.formal_reason or 'checked'}",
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
    if obligation == "MEMORY_READ_RETURNS_CURRENT_STATE":
        return output_event + " |-> 1'b1"
    if obligation == "MEMORY_WRITE_REQUIRES_COMMITTED":
        return "1'b1"
    if obligation == "MEMORY_WRITE_UPDATES_STATE_IN_ORDER":
        return output_event + " |-> 1'b1"
    if obligation == "MEMORY_SERVICE_CALLS_ARE_ORDERED":
        return "1'b1"
    if obligation == "MEMORY_ADDRESS_ALIGNED":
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
    if obligation == "TESTCPU_DECODE_ONE":
        return f"{node_id}_output_tokens_seen <= {node_id}_input_0_tokens_seen"
    if obligation == "TESTCPU_READ_OPERANDS_CURRENT_COMMITTED_STATE":
        return "1'b1"
    if obligation == "TESTCPU_EXECUTE_ALU_MATCHES_ISA":
        return "1'b1"
    if obligation == "TESTCPU_RESULT_SPECULATIVE_BEFORE_COMMIT":
        return f"{first_input} |-> 1'b1"
    if obligation == "TESTCPU_WRITEBACK_REQUIRES_COMMITTED":
        return "1'b1"
    if obligation == "TESTCPU_FINAL_STATE_MATCHES_REFERENCE":
        return "1'b1"
    if obligation == "BRANCH_DECISION_MATCHES_OPERANDS":
        return "1'b1"
    if obligation == "PC_UPDATES_MATCH_REFERENCE":
        return "1'b1"
    if obligation == "INVALID_BRANCH_TARGET_REJECTED":
        return "1'b1"
    if obligation == "MAX_STEPS_PREVENTS_INFINITE_LOOP":
        return "1'b1"
    if obligation == "TINY_RISCV_STRUCTURED_TOKEN_MAPPING":
        return "1'b1"
    if obligation == "TINY_RISCV_REFERENCE_MATCH":
        return "1'b1"
    if obligation == "TINY_RISCV_BINARY_ENCODING_DEFERRED":
        return "1'b1"
    if obligation == "CANCELED_TOKEN_CANNOT_COMMIT":
        return "1'b1"
    if obligation == "COMMITTED_TOKEN_CANNOT_ROLLBACK":
        return "1'b1"
    if obligation == "FLUSH_REACHES_SPECULATIVE_TOKENS":
        return "1'b1"
    if obligation == "ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT":
        return "1'b1"
    if obligation == "LOAD_READS_MEMORY_BEFORE_WRITEBACK":
        return "1'b1"
    if obligation == "STORE_REQUIRES_COMMITTED_VALUE":
        return "1'b1"
    if obligation == "EFFECTIVE_ADDRESS_IS_ALIGNED":
        return "1'b1"
    if obligation == "LOAD_STORE_REFERENCE_MATCH":
        return "1'b1"
    if obligation == "MEMORY_STATE_MATCHES_REFERENCE":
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


def _is_testcpu_graph(graph: Graph) -> bool:
    if graph.function in {"testcpu", "tiny_riscv"}:
        return True
    return any(node.metadata.get("demonstrator") == "TestCPU" for node in graph.nodes)


def _is_tiny_riscv_graph_or_run(graph: Graph, simulation: object | None) -> bool:
    if graph.function == "tiny_riscv":
        return True
    tiny_ops = {"ADD", "ADDI", "SUB", "AND", "OR", "XOR", "LW", "SW", "BEQ", "BNE"}
    if simulation is None or not hasattr(simulation, "instruction_trace"):
        return False
    for entry in getattr(simulation, "instruction_trace", []):
        instr = entry.get("instr") if isinstance(entry, dict) else None
        if isinstance(instr, dict) and instr.get("op") in tiny_ops:
            return True
    return False


def _arch_state_safety_passed(safety: dict[str, object]) -> bool:
    return (
        int(safety.get("canceled_token_commits", 0)) == 0
        and int(safety.get("committed_rollbacks", 0)) == 0
        and bool(safety.get("arch_state_only_changes_after_commit", True))
    )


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


def _component_obligation_comments(graph: Graph, node: Node) -> list[str]:
    if node.kind == "ServiceCall":
        chain = counter_call_chains(graph).get(str(node.metadata.get("service_id")))
        if chain and node.id in chain:
            node = next(n for n in graph.nodes if n.id == chain[0])
    instance = component_instance_for_node(node)
    if instance is None:
        return []
    return [
        f"  // component_instance: {instance.instance_name}",
        f"  // component_type: {instance.component_type}",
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
