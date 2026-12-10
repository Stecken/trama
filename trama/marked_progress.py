from __future__ import annotations

from collections import Counter
from graphlib import CycleError, TopologicalSorter
from typing import Any, Mapping

from .model import Graph


_UNIT_RATES = {"Map": (1, 1), "Buffer": (1, 1), "Fork": (1, 2), "Join2": (2, 1), "Join3": (3, 1)}


def certify_marked_progress(graph: Graph, initial_tokens: Mapping[str, int]) -> dict[str, Any]:
    """Inductive progress certificate for closed, connected, unit-rate TNet graphs."""
    by_id = {node.id: node for node in graph.nodes}
    channels = {channel.id: channel for channel in graph.channels}
    if not by_id or len(by_id) != len(graph.nodes) or len(channels) != len(graph.channels):
        return {"status": "unsupported", "reason": "expected a nonempty graph with unique node and channel IDs"}
    if initial_tokens.keys() - channels.keys():
        return {"status": "unsupported", "reason": "initial marking names an unknown channel"}

    inputs = Counter((channel.target.node, channel.target.port) for channel in graph.channels)
    outputs = Counter((channel.source.node, channel.source.port) for channel in graph.channels)
    expected_inputs = Counter((node.id, port) for node in graph.nodes for port in node.inputs)
    expected_outputs = Counter((node.id, port) for node in graph.nodes for port in node.outputs)
    if inputs != expected_inputs or outputs != expected_outputs or any(count != 1 for count in (*inputs.values(), *outputs.values())):
        return {"status": "unsupported", "reason": "each input and output port must have exactly one channel"}

    # A buffer is split into receive and send firings with an internal place.
    empty_dependencies: dict[tuple[str, str], list[tuple[str, str]]] = {}
    connected: dict[tuple[str, str], set[tuple[str, str]]] = {}

    def add_place(source: tuple[str, str], target: tuple[str, str], capacity: int, tokens: int) -> None:
        connected.setdefault(source, set()).add(target)
        connected.setdefault(target, set()).add(source)
        if tokens == 0:
            empty_dependencies.setdefault(target, []).append(source)
        if tokens == capacity:
            empty_dependencies.setdefault(source, []).append(target)

    for node in graph.nodes:
        if _UNIT_RATES.get(node.kind) != (len(node.inputs), len(node.outputs)):
            return {"status": "unsupported", "reason": f"{node.id} has no closed unit-rate firing rule"}
        if node.kind == "Buffer":
            depth = node.metadata.get("depth", 1)
            if type(depth) is not int or depth <= 0:
                return {"status": "unsupported", "reason": f"{node.id} requires a positive buffer depth"}
            add_place((node.id, "receive"), (node.id, "send"), depth, 0)

    for channel in graph.channels:
        tokens = initial_tokens.get(channel.id, 0)
        if type(tokens) is not int or not 0 <= tokens <= channel.capacity or channel.capacity <= 0:
            return {"status": "unsupported", "reason": f"{channel.id} has an invalid initial marking or capacity"}
        source = by_id[channel.source.node]
        target = by_id[channel.target.node]
        add_place(
            (source.id, "send" if source.kind == "Buffer" else "fire"),
            (target.id, "receive" if target.kind == "Buffer" else "fire"),
            channel.capacity, tokens,
        )

    remaining = set(connected)
    pending = [next(iter(remaining))]
    while pending:
        node = pending.pop()
        if node not in remaining:
            continue
        remaining.remove(node)
        pending.extend(connected[node] & remaining)
    if remaining:
        return {"status": "unsupported", "reason": "proof requires one weakly connected autonomous graph"}

    try:
        order = list(TopologicalSorter({node: empty_dependencies.get(node, []) for node in connected}).static_order())
    except CycleError as exc:
        return {"status": "blocked", "unmarked_cycle": [list(node) for node in exc.args[1]]}
    return {
        "status": "proven",
        "claim": "deadlock_freedom_and_infinite_firings_in_every_maximal_execution",
        "initial_tokens": dict(sorted(initial_tokens.items())),
        "zero_marking_topological_order": [list(node) for node in order],
        "assumptions": ["atomic unit-rate firings with total operator functions", "bounded FIFO channels", "the scheduler does not stop while a firing is enabled"],
    }
