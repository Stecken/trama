from __future__ import annotations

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


def analyze_effects_and_services(graph: Graph) -> EffectsReport:
    report = EffectsReport()
    declared_services = graph.service_instances
    calls_by_service: dict[str, list[str]] = defaultdict(list)

    for node in graph.nodes:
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

        if service_type and method and (service_type, method) != ("Counter", "inc"):
            report.errors.append(
                f"{node.id}: unsupported service method {service_type}.{method}"
            )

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
        if len(node_ids) > 1:
            report.errors.append(
                f"{service_id}: multiple unordered writers to one service instance "
                f"({', '.join(node_ids)})"
            )

    return report


def _is_service_call(node: Node) -> bool:
    return node.kind == "ServiceCall" or bool(node.metadata.get("effectful"))


def _metadata_string(node: Node, key: str) -> str:
    value = node.metadata.get(key)
    return value if isinstance(value, str) else ""


def _format_effect_errors(report: EffectsReport) -> str:
    joined = "; ".join(report.errors)
    return f"effects and services rejected graph: {joined}"
