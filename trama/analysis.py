from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Set

from .effects import EffectsReport, analyze_effects_and_services
from .linearity import LinearityReport, analyze_linear_stream_usage
from .model import Graph
from .progress import join_rate_contracts
from .obligations import ObligationCoverage, list_obligations_for_node, validate_obligation_coverage
from .semantics import semantics_for_node


@dataclass
class AnalysisReport:
    cycles: List[List[str]] = field(default_factory=list)
    join_rates: list[dict] = field(default_factory=list)
    capacity_errors: List[str] = field(default_factory=list)
    arbitration_points: List[str] = field(default_factory=list)
    formal_properties: List[str] = field(default_factory=list)
    operator_obligations: Dict[str, List[str]] = field(default_factory=dict)
    linearity: LinearityReport = field(default_factory=LinearityReport)
    effects: EffectsReport = field(default_factory=EffectsReport)
    obligation_coverage: List[ObligationCoverage] = field(default_factory=list)
    simulation: Any = None
    hdl_equivalence: Any = None
    formal_result: Any = None
    asic_flow: Any = None
    synthesis_result: Any = None
    activity_result: Any = None
    energy_result: Any = None
    contracts: Any = None
    token_accounting: Any = None
    graph_invariants: Any = None
    source_result: Any = None
    notes: List[str] = field(default_factory=list)

    @property
    def structural_deadlock_status(self) -> str:
        if self.cycles:
            return "requires proof or explicit buffering"
        if any(join["status"] != "equal_by_construction" for join in self.join_rates):
            return "acyclic; join input balance requires a progress contract"
        return "passed"

    @property
    def boundedness_status(self) -> str:
        if self.capacity_errors:
            return "failed"
        return "passed"


def analyze_graph(graph: Graph) -> AnalysisReport:
    report = AnalysisReport()

    for channel in graph.channels:
        if channel.capacity <= 0:
            report.capacity_errors.append(
                f"{channel.id}: capacity must be positive, found {channel.capacity}"
            )

    report.cycles = _find_cycles(graph)
    report.join_rates = join_rate_contracts(graph)
    report.linearity = analyze_linear_stream_usage(graph)
    report.effects = analyze_effects_and_services(graph)
    report.obligation_coverage = validate_obligation_coverage(graph)
    report.arbitration_points = [
        node.id for node in graph.nodes if node.kind in {"Merge", "Arbiter"}
    ]

    for node in graph.nodes:
        semantics = semantics_for_node(node)
        if semantics is None:
            continue
        obligation_specs = list_obligations_for_node(node)
        obligations = [spec.obligation_id for spec in obligation_specs]
        report.operator_obligations[node.id] = obligations
        report.formal_properties.extend(
            f"{node.id}: {spec.obligation_id} ({spec.semantic_version})"
            for spec in obligation_specs
        )

    report.formal_properties.extend(
        [
            "token conservation constraints generated",
            "linear token discipline obligations checked",
            "four-phase bundled-data protocol assertions generated",
            "bounded channel capacity checks generated",
            "structural deadlock check generated",
        ]
    )

    if not report.arbitration_points:
        report.notes.append("deterministic graph: no explicit arbitration points")

    if not report.cycles:
        report.notes.append("the cycle scan checks topology; complete progress also depends on token rates and the environment")

    return report


def _find_cycles(graph: Graph) -> List[List[str]]:
    adjacency: Dict[str, List[str]] = {node.id: [] for node in graph.nodes}
    for channel in graph.channels:
        adjacency.setdefault(channel.source.node, []).append(channel.target.node)

    visited: Set[str] = set()
    on_stack: Set[str] = set()
    stack: List[str] = []
    cycles: List[List[str]] = []

    def visit(node: str) -> None:
        visited.add(node)
        on_stack.add(node)
        stack.append(node)

        for nxt in adjacency.get(node, []):
            if nxt not in visited:
                visit(nxt)
            elif nxt in on_stack:
                start = stack.index(nxt)
                cycles.append(stack[start:] + [nxt])

        stack.pop()
        on_stack.remove(node)

    for node in list(adjacency):
        if node not in visited:
            visit(node)

    return cycles
