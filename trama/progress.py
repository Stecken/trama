"""Cardinality obligations at rendezvous and evidence from one simulated execution."""
from __future__ import annotations

from graphlib import CycleError, TopologicalSorter

from .model import Graph


def join_rate_contracts(graph: Graph) -> list[dict]:
    """Track equality of complete stream counts, independently of their values."""
    incoming = {node.id: {} for node in graph.nodes}
    for edge in graph.channels:
        incoming[edge.target.node][edge.target.port] = (edge.source.node, edge.source.port)
    nodes = {node.id: node for node in graph.nodes}
    try:
        order = list(TopologicalSorter({
            name: {source for source, _ in ports.values()} for name, ports in incoming.items()
        }).static_order())
    except CycleError:
        return [{"node": node.id, "status": "unknown", "reason": "cyclic dependency"}
                for node in graph.nodes if node.kind.startswith("Join")]

    counts = {}
    joins = []
    for name in order:
        node = nodes[name]
        inputs = [counts.get(incoming[name].get(port)) for port in node.inputs]
        # Different symbols may still have equal counts for particular inputs.
        # A filter or arbiter starts a new symbol, shared by a subsequent fork.
        shared = None
        if node.kind in {"Map", "Buffer", "Fork", "Scan"} and len(inputs) == 1:
            shared = inputs[0]
        if node.kind.startswith("Join"):
            equal = bool(inputs) and inputs[0] is not None and len(set(inputs)) == 1
            joins.append({"node": name, "status": "equal_by_construction" if equal else "requires_input_balance",
                          "input_counts": dict(zip(node.inputs, inputs))})
            if equal:
                shared = inputs[0]
        for port in node.outputs:
            counts[name, port] = shared or f"{name}.{port}"
    return joins
