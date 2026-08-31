from __future__ import annotations

from dataclasses import dataclass

from .model import Graph, Node
from .semantics import (
    OBLIGATION_DETAILS,
    ObligationSpec,
    obligation_names_for_node,
    semantics_for_node,
    semantics_for_node_all,
)


DOCUMENTED_SEMANTICS = {
    "map.v0.1",
    "filter.v0.1",
    "buffer.v0.1",
    "join.v0.1",
    "fork.v0.3",
    "drop.v0.3",
    "merge.v0.3",
    "map_effect.v0.6",
    "service_call.v0.6",
    "counter.inc.v0.6",
    "speculative_tag.v0.7",
    "commit_in_order.v0.7",
    "regfile.read.v0.7",
    "regfile.write.v0.7",
    "memory.read.v2.1",
    "memory.write.v2.1",
    "decode.v0.8",
    "read_operands.v0.8",
    "execute_alu.v0.8",
    "testcpu.decode.v1.9",
    "testcpu.read_operands.v1.9",
    "testcpu.execute_alu.v1.9",
    "testcpu.control_flow.v2.3",
    "testcpu.tiny_riscv.v2.5",
    "testcpu.flush_rollback.v2.4",
    "testcpu.commit.v1.9",
    "testcpu.writeback.v1.9",
    "testcpu.load_store.v2.2",
    "testcpu.load_store_writeback.v2.2",
    "delay.v1.0",
    "scan.v1.0",
    "reduce.v1.0",
    "window.v1.0",
    "route.v1.0",
    "feedback.v1.0",
}

SIMULATOR_SUPPORTED_SEMANTICS = {
    "map.v0.1",
    "filter.v0.1",
    "buffer.v0.1",
    "join.v0.1",
    "fork.v0.3",
    "drop.v0.3",
    "merge.v0.3",
    "map_effect.v0.6",
    "service_call.v0.6",
    "counter.inc.v0.6",
    "speculative_tag.v0.7",
    "commit_in_order.v0.7",
    "regfile.read.v0.7",
    "regfile.write.v0.7",
    "memory.read.v2.1",
    "memory.write.v2.1",
    "decode.v0.8",
    "read_operands.v0.8",
    "execute_alu.v0.8",
    "testcpu.decode.v1.9",
    "testcpu.read_operands.v1.9",
    "testcpu.execute_alu.v1.9",
    "testcpu.control_flow.v2.3",
    "testcpu.tiny_riscv.v2.5",
    "testcpu.flush_rollback.v2.4",
    "testcpu.commit.v1.9",
    "testcpu.writeback.v1.9",
    "testcpu.load_store.v2.2",
    "testcpu.load_store_writeback.v2.2",
    "delay.v1.0",
    "scan.v1.0",
    "reduce.v1.0",
    "window.v1.0",
    "route.v1.0",
    "feedback.v1.0",
}


@dataclass(frozen=True)
class ObligationCoverage:
    semantic_version: str
    docs: bool
    registry: bool
    report_rendering: bool
    properties_sv: bool
    simulator: bool

    @property
    def complete(self) -> bool:
        return all(
            [
                self.docs,
                self.registry,
                self.report_rendering,
                self.properties_sv,
                self.simulator,
            ]
        )


def list_obligations_for_node(node: Node) -> tuple[ObligationSpec, ...]:
    semantics_items = semantics_for_node_all(node)
    if not semantics_items:
        return ()

    obligation_ids = obligation_names_for_node(node)
    registered: dict[str, ObligationSpec] = {}
    for semantics in semantics_items:
        for spec in OBLIGATION_DETAILS.get(semantics.id, ()):
            registered.setdefault(spec.obligation_id, spec)
    return tuple(
        registered[obligation_id]
        for obligation_id in obligation_ids
        if obligation_id in registered
    )


def list_obligations_for_graph(graph: Graph) -> dict[str, tuple[ObligationSpec, ...]]:
    return {
        node.id: list_obligations_for_node(node)
        for node in graph.nodes
        if list_obligations_for_node(node)
    }


def render_obligation_table(graph: Graph) -> str:
    lines: list[str] = []
    for node in graph.nodes:
        semantics_items = semantics_for_node_all(node)
        if not semantics_items:
            continue
        lines.append(f"{node.id}: {', '.join(item.id for item in semantics_items)}")
        for spec in list_obligations_for_node(node):
            lines.append(
                f"  {spec.obligation_id}: kind={spec.obligation_kind}, "
                f"severity={spec.severity}, simulator={spec.simulator_check_name or 'none'}, "
                f"sva={spec.sva_monitor_name or 'none'}, "
                f"formal={spec.formal_status}, harness={spec.expected_harness}"
            )
    return "\n".join(lines)


def validate_obligation_coverage(graph: Graph) -> list[ObligationCoverage]:
    semantic_versions = []
    for node in graph.nodes:
        for semantics in semantics_for_node_all(node):
            if semantics.id in semantic_versions:
                continue
            semantic_versions.append(semantics.id)

    coverage: list[ObligationCoverage] = []
    for semantic_version in semantic_versions:
        specs = OBLIGATION_DETAILS.get(semantic_version, ())
        coverage.append(
            ObligationCoverage(
                semantic_version=semantic_version,
                docs=semantic_version in DOCUMENTED_SEMANTICS,
                registry=bool(specs),
                report_rendering=bool(specs),
                properties_sv=bool(specs) and all(spec.sva_monitor_name for spec in specs),
                simulator=semantic_version in SIMULATOR_SUPPORTED_SEMANTICS,
            )
        )
    return coverage
