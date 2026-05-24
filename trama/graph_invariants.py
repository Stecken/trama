from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import __version__
from .model import Channel, Graph, Node, PortRef


GRAPH_INVARIANT_VERSION = "graph_invariants.v2.9"

_STATE_SERVICE_TYPES = {"RegFile", "MemoryService"}
_EXPLICIT_BUFFER_KINDS = {"Buffer", "Delay", "Fifo", "FIFO"}


def check_graph_invariants(
    graph: Graph,
    *,
    source_file: str | None = None,
    entry: str | None = None,
) -> dict[str, Any]:
    """Run TRAMA-native graph invariant checks without invoking HDL tools."""

    node_by_id = {node.id: node for node in graph.nodes}
    incoming_by_port = _channels_by_port(graph.channels, source=False)
    outgoing_by_port = _channels_by_port(graph.channels, source=True)

    checks = [
        _check_producer_consumer_ports(graph, node_by_id),
        _check_no_implicit_fanout(graph, outgoing_by_port),
        _check_no_implicit_merge(graph, incoming_by_port),
        _check_no_implicit_discard(graph, outgoing_by_port),
        _check_no_unbuffered_cycle(graph, node_by_id),
        _check_explicit_arbitration_points(graph, incoming_by_port),
        _check_effect_ordering_domains(graph),
        _check_service_single_writer(graph),
        _check_speculative_to_committed_boundary(graph),
        _check_architectural_state_write_constraints(graph),
    ]
    failed = [check for check in checks if check["status"] == "failed"]
    diagnostics = [
        diagnostic
        for check in checks
        for diagnostic in check.get("diagnostics", [])
    ]
    summary = {
        "total": len(checks),
        "passed": len(checks) - len(failed),
        "failed": len(failed),
        "warnings": 0,
    }
    return {
        "version": __version__,
        "invariant_version": GRAPH_INVARIANT_VERSION,
        "source": source_file,
        "entry": entry or graph.function,
        "graph": graph.name,
        "status": "failed" if failed else "passed",
        "summary": summary,
        "checks": checks,
        "diagnostics": diagnostics,
        "limitations": [
            "Graph invariants are static structural checks, not HDL formal proofs.",
            "They do not prove functional equivalence, timing closure, or liveness.",
            "Cycle checks identify missing explicit buffers but do not prove progress.",
            "Service checks enforce visible metadata contracts and bounded single-writer structure.",
        ],
    }


def write_graph_invariants_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def render_graph_invariants_markdown(result: dict[str, Any]) -> str:
    summary = result.get("summary") or {}
    lines = [
        "# TRAMA Graph Invariants",
        "",
        f"- status: `{result.get('status')}`",
        f"- graph: `{result.get('graph')}`",
        f"- entry: `{result.get('entry')}`",
        f"- checks: `{summary.get('passed', 0)}/{summary.get('total', 0)}` passed",
        f"- failed checks: `{summary.get('failed', 0)}`",
        "",
        "## Checks",
        "",
    ]
    for check in result.get("checks", []):
        lines.append(f"- `{check.get('id')}`: `{check.get('status')}`")
        for diagnostic in check.get("diagnostics", [])[:6]:
            lines.append(f"  - {diagnostic.get('message')}")
        if len(check.get("diagnostics", [])) > 6:
            lines.append("  - ...")
    lines.extend(["", "## Limitations", ""])
    for limitation in result.get("limitations", []):
        lines.append(f"- {limitation}")
    lines.append("")
    return "\n".join(lines)


def write_graph_invariants_markdown(path: Path, result: dict[str, Any]) -> None:
    path.write_text(render_graph_invariants_markdown(result), encoding="utf-8")


def _check_producer_consumer_ports(graph: Graph, node_by_id: dict[str, Node]) -> dict[str, Any]:
    diagnostics: list[dict[str, Any]] = []
    for channel in graph.channels:
        source = node_by_id.get(channel.source.node)
        target = node_by_id.get(channel.target.node)
        if source is None:
            diagnostics.append(
                _diagnostic(
                    f"{channel.id}: source node {channel.source.node!r} is not declared",
                    channel=channel.id,
                )
            )
        elif channel.source.port not in source.outputs:
            diagnostics.append(
                _diagnostic(
                    f"{channel.id}: source port {channel.source.node}.{channel.source.port} "
                    "is not an output port",
                    channel=channel.id,
                    node=channel.source.node,
                    port=channel.source.port,
                )
            )
        if target is None:
            diagnostics.append(
                _diagnostic(
                    f"{channel.id}: target node {channel.target.node!r} is not declared",
                    channel=channel.id,
                )
            )
        elif channel.target.port not in target.inputs:
            diagnostics.append(
                _diagnostic(
                    f"{channel.id}: target port {channel.target.node}.{channel.target.port} "
                    "is not an input port",
                    channel=channel.id,
                    node=channel.target.node,
                    port=channel.target.port,
                )
            )
    return _check(
        "PRODUCER_CONSUMER_PORTS",
        "Every channel must connect one declared output port to one declared input port.",
        diagnostics,
    )


def _check_no_implicit_fanout(
    graph: Graph,
    outgoing_by_port: dict[tuple[str, str], list[Channel]],
) -> dict[str, Any]:
    diagnostics = []
    for (node_id, port), channels in sorted(outgoing_by_port.items()):
        if len(channels) <= 1:
            continue
        diagnostics.append(
            _diagnostic(
                f"{node_id}.{port}: hidden fanout to {len(channels)} consumers; "
                "use an explicit fork with distinct output ports",
                node=node_id,
                port=port,
                channels=[channel.id for channel in channels],
            )
        )
    return _check(
        "NO_IMPLICIT_FANOUT",
        "One output port may drive at most one stream consumer unless the graph uses explicit resource operators.",
        diagnostics,
    )


def _check_no_implicit_merge(
    graph: Graph,
    incoming_by_port: dict[tuple[str, str], list[Channel]],
) -> dict[str, Any]:
    diagnostics = []
    for (node_id, port), channels in sorted(incoming_by_port.items()):
        if len(channels) <= 1:
            continue
        diagnostics.append(
            _diagnostic(
                f"{node_id}.{port}: {len(channels)} producers drive one input; "
                "use an explicit merge/arbitration operator",
                node=node_id,
                port=port,
                channels=[channel.id for channel in channels],
            )
        )
    return _check(
        "NO_IMPLICIT_MERGE",
        "One input port may be driven by at most one stream producer.",
        diagnostics,
    )


def _check_no_implicit_discard(
    graph: Graph,
    outgoing_by_port: dict[tuple[str, str], list[Channel]],
) -> dict[str, Any]:
    diagnostics = []
    for node in graph.nodes:
        for port in node.outputs:
            if outgoing_by_port.get((node.id, port)):
                continue
            if _is_external_output(node) or _is_explicit_drop(node):
                continue
            diagnostics.append(
                _diagnostic(
                    f"{node.id}.{port}: produced stream is not consumed; use explicit drop",
                    node=node.id,
                    port=port,
                )
            )
    return _check(
        "NO_IMPLICIT_DISCARD",
        "Produced streams must be consumed or explicitly dropped.",
        diagnostics,
    )


def _check_no_unbuffered_cycle(
    graph: Graph,
    node_by_id: dict[str, Node],
) -> dict[str, Any]:
    diagnostics = []
    for cycle in _find_cycles(graph):
        cycle_nodes = cycle[:-1]
        has_explicit_buffer = any(
            (node_by_id.get(node_id) and node_by_id[node_id].kind in _EXPLICIT_BUFFER_KINDS)
            for node_id in cycle_nodes
        )
        if has_explicit_buffer:
            continue
        diagnostics.append(
            _diagnostic(
                "unbuffered cycle detected: " + " -> ".join(cycle),
                nodes=cycle_nodes,
            )
        )
    return _check(
        "NO_UNBUFFERED_CYCLE",
        "Feedback cycles must include an explicit buffer or remain separately proven.",
        diagnostics,
    )


def _check_explicit_arbitration_points(
    graph: Graph,
    incoming_by_port: dict[tuple[str, str], list[Channel]],
) -> dict[str, Any]:
    diagnostics = []
    node_by_id = {node.id: node for node in graph.nodes}
    for (node_id, port), channels in sorted(incoming_by_port.items()):
        if len(channels) <= 1:
            continue
        node = node_by_id.get(node_id)
        if node is None or node.kind not in {"Merge", "Arbiter"}:
            diagnostics.append(
                _diagnostic(
                    f"{node_id}.{port}: multiple incoming streams without explicit arbitration",
                    node=node_id,
                    port=port,
                    channels=[channel.id for channel in channels],
                )
            )
    for node in graph.nodes:
        if node.kind == "Merge" and not node.metadata.get("policy"):
            diagnostics.append(
                _diagnostic(f"{node.id}: merge requires an explicit arbitration policy", node=node.id)
            )
    return _check(
        "EXPLICIT_ARBITRATION_POINTS",
        "Many-to-one stream selection must be represented by an explicit arbitration node.",
        diagnostics,
    )


def _check_effect_ordering_domains(graph: Graph) -> dict[str, Any]:
    diagnostics = []
    for node in graph.nodes:
        if not _is_service_call(node):
            continue
        service_id = _metadata_string(node, "service_id")
        service_type = _metadata_string(node, "service_type")
        method = _metadata_string(node, "method")
        effect_type = _metadata_string(node, "effect_type")
        ordering_domain = _metadata_string(node, "ordering_domain")
        if not service_id:
            diagnostics.append(_diagnostic(f"{node.id}: service call requires service_id", node=node.id))
        elif service_id not in graph.service_instances:
            diagnostics.append(
                _diagnostic(
                    f"{node.id}: service call uses undeclared service {service_id!r}",
                    node=node.id,
                )
            )
        if not service_type:
            diagnostics.append(_diagnostic(f"{node.id}: service call requires service_type", node=node.id))
        elif service_id and graph.service_instances.get(service_id) != service_type:
            diagnostics.append(
                _diagnostic(
                    f"{node.id}: service type mismatch for {service_id!r}",
                    node=node.id,
                )
            )
        if not method:
            diagnostics.append(_diagnostic(f"{node.id}: service call requires method", node=node.id))
        if not effect_type:
            diagnostics.append(_diagnostic(f"{node.id}: service call requires effect_type", node=node.id))
        if not ordering_domain:
            diagnostics.append(
                _diagnostic(f"{node.id}: service call requires ordering_domain", node=node.id)
            )
        elif service_id and ordering_domain != f"service:{service_id}":
            diagnostics.append(
                _diagnostic(
                    f"{node.id}: ordering_domain {ordering_domain!r} must be service:{service_id}",
                    node=node.id,
                )
            )
    return _check(
        "EFFECT_ORDERING_DOMAINS",
        "Effectful service calls must name a declared service and explicit ordering domain.",
        diagnostics,
    )


def _check_service_single_writer(graph: Graph) -> dict[str, Any]:
    diagnostics = []
    writers_by_service: dict[str, list[str]] = defaultdict(list)
    for node in graph.nodes:
        if not _is_state_write(node):
            continue
        service_id = _metadata_string(node, "service_id") or "<missing>"
        writers_by_service[service_id].append(node.id)
    for service_id, writers in sorted(writers_by_service.items()):
        if len(writers) > 1:
            diagnostics.append(
                _diagnostic(
                    f"{service_id}: multiple state writers without a graph-level arbitration point "
                    f"({', '.join(writers)})",
                    service_id=service_id,
                    nodes=writers,
                )
            )
    return _check(
        "SERVICE_SINGLE_WRITER",
        "Architectural state services may have only one visible writer in the current graph-level model.",
        diagnostics,
    )


def _check_speculative_to_committed_boundary(graph: Graph) -> dict[str, Any]:
    diagnostics = []
    for node in graph.nodes:
        if node.kind == "SpeculativeTag":
            if node.metadata.get("output_value_state") != "speculative":
                diagnostics.append(
                    _diagnostic(
                        f"{node.id}: speculative tag must produce Speculative<T>",
                        node=node.id,
                    )
                )
        if node.kind == "Commit":
            if node.metadata.get("input_value_state") != "speculative":
                diagnostics.append(
                    _diagnostic(f"{node.id}: commit must consume Speculative<T>", node=node.id)
                )
            if node.metadata.get("output_value_state") != "committed":
                diagnostics.append(
                    _diagnostic(f"{node.id}: commit must produce Committed<T>", node=node.id)
                )
        if _is_state_write(node) and node.metadata.get("input_value_state") != "committed":
            diagnostics.append(
                _diagnostic(
                    f"{node.id}: architectural write must cross a committed boundary first",
                    node=node.id,
                )
            )
    return _check(
        "SPECULATIVE_TO_COMMITTED_BOUNDARY",
        "Speculative values must pass through commit before architectural state writes.",
        diagnostics,
    )


def _check_architectural_state_write_constraints(graph: Graph) -> dict[str, Any]:
    diagnostics = []
    for node in graph.nodes:
        if node.kind != "ServiceCall":
            text = " ".join(
                str(value)
                for key, value in node.metadata.items()
                if key in {"function", "effect"}
            )
            if "regs0.write" in text or "mem0.write" in text:
                diagnostics.append(
                    _diagnostic(
                        f"{node.id}: architectural state write appears outside ServiceCall",
                        node=node.id,
                    )
                )
            continue
        if not _is_state_write(node):
            continue
        service_type = _metadata_string(node, "service_type")
        method = _metadata_string(node, "method")
        if service_type not in _STATE_SERVICE_TYPES or method != "write":
            diagnostics.append(
                _diagnostic(
                    f"{node.id}: architectural state write uses unsupported service method "
                    f"{service_type}.{method}",
                    node=node.id,
                )
            )
        if not bool(node.metadata.get("architectural_state")):
            diagnostics.append(
                _diagnostic(f"{node.id}: state write must be architectural_state=true", node=node.id)
            )
        if node.metadata.get("requires_value_state") != "committed":
            diagnostics.append(
                _diagnostic(
                    f"{node.id}: state write must require Committed<T>",
                    node=node.id,
                )
            )
        if node.metadata.get("input_value_state") != "committed":
            diagnostics.append(
                _diagnostic(
                    f"{node.id}: state write input_value_state must be committed",
                    node=node.id,
                )
            )
    return _check(
        "ARCH_STATE_WRITE_CONSTRAINTS",
        "RegFile and MemoryService writes must be explicit committed ServiceCall nodes.",
        diagnostics,
    )


def _channels_by_port(
    channels: list[Channel],
    *,
    source: bool,
) -> dict[tuple[str, str], list[Channel]]:
    by_port: dict[tuple[str, str], list[Channel]] = defaultdict(list)
    for channel in channels:
        ref = channel.source if source else channel.target
        by_port[(ref.node, ref.port)].append(channel)
    return by_port


def _find_cycles(graph: Graph) -> list[list[str]]:
    adjacency: dict[str, list[str]] = {node.id: [] for node in graph.nodes}
    for channel in graph.channels:
        adjacency.setdefault(channel.source.node, []).append(channel.target.node)

    visited: set[str] = set()
    stack: list[str] = []
    on_stack: set[str] = set()
    cycles: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()

    def visit(node_id: str) -> None:
        visited.add(node_id)
        on_stack.add(node_id)
        stack.append(node_id)
        for target in adjacency.get(node_id, []):
            if target not in visited:
                visit(target)
            elif target in on_stack:
                start = stack.index(target)
                cycle = stack[start:] + [target]
                key = tuple(cycle)
                if key not in seen:
                    seen.add(key)
                    cycles.append(cycle)
        stack.pop()
        on_stack.remove(node_id)

    for node in list(adjacency):
        if node not in visited:
            visit(node)
    return cycles


def _check(check_id: str, description: str, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": check_id,
        "status": "failed" if diagnostics else "passed",
        "severity": "error",
        "description": description,
        "diagnostics": diagnostics,
    }


def _diagnostic(message: str, **fields: Any) -> dict[str, Any]:
    return {"message": message, **{key: value for key, value in fields.items() if value is not None}}


def _metadata_string(node: Node, key: str) -> str:
    value = node.metadata.get(key)
    return value if isinstance(value, str) else ""


def _is_service_call(node: Node) -> bool:
    return node.kind == "ServiceCall" or bool(node.metadata.get("effectful"))


def _is_state_write(node: Node) -> bool:
    return (
        node.kind == "ServiceCall"
        and node.metadata.get("method") == "write"
        and node.metadata.get("service_type") in _STATE_SERVICE_TYPES
    )


def _is_external_output(node: Node) -> bool:
    return bool(node.metadata.get("external_output")) or node.kind == "Output"


def _is_explicit_drop(node: Node) -> bool:
    return node.kind == "Drop"
