from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from .diagnostics import TramaError
from .model import Graph, Node


class EffectsError(TramaError):
    pass


@dataclass
class ServiceUsage:
    node_id: str
    service_id: str
    service_type: str
    method: str
    effect_type: str
    ordering_domain: str


@dataclass
class EffectsReport:
    service_usages: list[ServiceUsage] = field(default_factory=list)
    speculative_nodes: list[str] = field(default_factory=list)
    commit_nodes: list[str] = field(default_factory=list)
    architectural_state_services: list[str] = field(default_factory=list)
    writes_requiring_committed_values: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "rejected" if self.errors else "accepted"

    @property
    def services_used(self) -> list[str]:
        return sorted({usage.service_type for usage in self.service_usages})

    @property
    def service_instances(self) -> list[str]:
        return sorted({usage.service_id for usage in self.service_usages})

    @property
    def effectful_nodes(self) -> list[str]:
        return [usage.node_id for usage in self.service_usages]


def validate_effects_and_services(graph: Graph) -> EffectsReport:
    report = analyze_effects_and_services(graph)
    if report.errors:
        raise EffectsError(_format_effect_errors(report))
    return report


def counter_call_chains(graph: Graph) -> dict[str, list[str]]:
    """Identify one uninterrupted UInt<32> chain containing every call to a counter."""
    chains = {}
    for service, kind in graph.service_instances.items():
        if kind != "Counter":
            continue
        clients = [n for n in graph.nodes if n.metadata.get("service_id") == service and _is_service_call(n)]
        if not clients or any(n.kind != "ServiceCall" or n.metadata.get("method") != "inc" for n in clients):
            continue
        ids = {n.id for n in clients}
        following = {}
        heads = []
        for node in clients:
            inputs = [c for c in graph.channels if c.target.node == node.id]
            outputs = [c for c in graph.channels if c.source.node == node.id]
            if len(inputs) != 1 or len(outputs) != 1 or inputs[0].payload_type != "UInt<32>" or outputs[0].payload_type != "UInt<32>":
                break
            if inputs[0].source.node not in ids:
                heads.append(node.id)
            following[node.id] = outputs[0].target.node
        if len(following) != len(ids) or len(heads) != 1:
            continue
        chain = []
        current = heads[0]
        while current in following and len(chain) < len(ids):
            chain.append(current)
            current = following[current]
        if current not in ids and len(chain) == len(ids):
            chains[service] = chain
    return chains


def analyze_effects_and_services(graph: Graph) -> EffectsReport:
    report = EffectsReport()
    declared_services = graph.service_instances
    calls_by_service: dict[str, list[str]] = defaultdict(list)

    for node in graph.nodes:
        if node.kind == "SpeculativeTag":
            report.speculative_nodes.append(node.id)
        if node.kind == "Commit":
            report.commit_nodes.append(node.id)
            if node.metadata.get("input_value_state") != "speculative":
                report.errors.append(
                    f"{node.id}: commit_in_order requires Speculative<T> input"
                )
            if node.metadata.get("output_value_state") != "committed":
                report.errors.append(
                    f"{node.id}: commit_in_order must produce Committed<T>"
                )

        _check_architectural_state_hidden_write(report, node)

        if node.kind == "ReadOperands":
            _check_read_operands_node(report, graph, node)

        if not _is_service_call(node):
            continue

        service_id = _metadata_string(node, "service_id")
        service_type = _metadata_string(node, "service_type")
        method = _metadata_string(node, "method")
        effect_type = _metadata_string(node, "effect_type")
        ordering_domain = _metadata_string(node, "ordering_domain")

        if not service_id:
            report.errors.append(f"{node.id}: service_call requires service_id metadata")
        elif service_id not in declared_services:
            report.errors.append(
                f"{node.id}: service_call uses undeclared service {service_id!r}"
            )

        if not service_type:
            report.errors.append(f"{node.id}: service_call requires service_type metadata")
        elif service_id and declared_services.get(service_id) != service_type:
            report.errors.append(
                f"{node.id}: service type mismatch for {service_id!r}; "
                f"declared {declared_services.get(service_id)!r}, node has {service_type!r}"
            )

        if not method:
            report.errors.append(f"{node.id}: service_call requires method metadata")
        if not effect_type:
            report.errors.append(f"{node.id}: service_call requires effect_type metadata")
        if not ordering_domain:
            report.errors.append(f"{node.id}: service_call requires ordering_domain metadata")

        if service_type and bool(node.metadata.get("architectural_state")):
            if service_id not in report.architectural_state_services:
                report.architectural_state_services.append(service_id)

        supported_methods = {
            ("Counter", "inc"),
            ("RegFile", "read"),
            ("RegFile", "write"),
            ("MemoryService", "read"),
            ("MemoryService", "write"),
        }
        if service_type and method and (service_type, method) not in supported_methods:
            report.errors.append(
                f"{node.id}: unsupported service method {service_type}.{method}"
            )

        if service_type == "RegFile" and method == "write":
            report.writes_requiring_committed_values.append(node.id)
            if not bool(node.metadata.get("architectural_state")):
                report.errors.append(
                    f"{node.id}: RegFile.write must be marked architectural_state=true"
                )
            input_state = node.metadata.get("input_value_state")
            if input_state == "speculative":
                report.errors.append(
                    f"{node.id}: Speculative<T> cannot write architectural state"
                )
            elif input_state != "committed":
                report.errors.append(
                    f"{node.id}: RegFile.write requires Committed<T>, found {input_state or 'unknown'}"
                )

        if service_type == "MemoryService" and method == "write":
            report.writes_requiring_committed_values.append(node.id)
            if not bool(node.metadata.get("architectural_state")):
                report.errors.append(
                    f"{node.id}: MemoryService.write must be marked architectural_state=true"
                )
            input_state = node.metadata.get("input_value_state")
            if input_state == "speculative":
                report.errors.append(
                    f"{node.id}: Speculative<T> cannot write MemoryService state"
                )
            elif input_state != "committed":
                report.errors.append(
                    f"{node.id}: MemoryService.write requires Committed<T>, found {input_state or 'unknown'}"
                )

        if service_type == "MemoryService" and method in {"read", "write"}:
            address = node.metadata.get("address")
            if address is not None:
                try:
                    _validate_memory_address(int(address))
                except ValueError as exc:
                    report.errors.append(f"{node.id}: {exc}")

        if service_id:
            calls_by_service[service_id].append(node.id)
        report.service_usages.append(
            ServiceUsage(
                node_id=node.id,
                service_id=service_id or "<missing>",
                service_type=service_type or "<missing>",
                method=method or "<missing>",
                effect_type=effect_type or "<missing>",
                ordering_domain=ordering_domain or "<missing>",
            )
        )

    for service_id, node_ids in calls_by_service.items():
        service_type = declared_services.get(service_id)
        write_nodes = [
            node_id
            for node_id in node_ids
            if _is_state_writing_service_call(_node_by_id(graph, node_id))
        ]
        if service_type == "Counter" and len(node_ids) > 1:
            if service_id not in counter_call_chains(graph):
                report.errors.append(
                    f"{service_id}: multiple unordered writers to one service instance "
                    f"({', '.join(node_ids)})"
                )
        elif len(write_nodes) > 1:
            report.errors.append(
                f"{service_id}: multiple unordered writers to one service instance "
                f"({', '.join(write_nodes)})"
            )

    return report


def _is_service_call(node: Node) -> bool:
    return node.kind == "ServiceCall" or bool(node.metadata.get("effectful"))


def _metadata_string(node: Node, key: str) -> str:
    value = node.metadata.get(key)
    return value if isinstance(value, str) else ""


def _check_architectural_state_hidden_write(report: EffectsReport, node: Node) -> None:
    if node.kind == "ServiceCall":
        return
    text = " ".join(
        str(value)
        for key, value in node.metadata.items()
        if key in {"function", "effect"}
    )
    if re.search(r"\b(?:regs0|mem0)\s*\.\s*write\s*\(", text):
        report.errors.append(f"{node.id}: architectural state write outside service_call")


def _check_read_operands_node(report: EffectsReport, graph: Graph, node: Node) -> None:
    service_id = _metadata_string(node, "service_id")
    if not service_id:
        report.errors.append(f"{node.id}: read_operands requires service_id metadata")
        return
    if service_id not in graph.service_instances:
        report.errors.append(f"{node.id}: read_operands uses undeclared service {service_id!r}")
        return
    if graph.service_instances.get(service_id) != "RegFile":
        report.errors.append(f"{node.id}: read_operands requires a RegFile service")
        return
    if service_id not in report.architectural_state_services:
        report.architectural_state_services.append(service_id)


def _is_state_writing_service_call(node: Node | None) -> bool:
    if node is None:
        return False
    return (
        node.kind == "ServiceCall"
        and node.metadata.get("method") == "write"
        and node.metadata.get("service_type") in {"RegFile", "MemoryService"}
    )


def _validate_memory_address(address: int) -> None:
    if address < 0 or address > 0xFFFFFFFF:
        raise ValueError("MemoryService address must be in range 0..2^32-1")
    if address % 4 != 0:
        raise ValueError("MemoryService address must be 4-byte aligned")


def _node_by_id(graph: Graph, node_id: str) -> Node | None:
    for node in graph.nodes:
        if node.id == node_id:
            return node
    return None


def _format_effect_errors(report: EffectsReport) -> str:
    joined = "; ".join(report.errors)
    return f"effects and services rejected graph: {joined}"
