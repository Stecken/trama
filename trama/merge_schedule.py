"""Find a complete TNet firing sequence for observed outputs and counter states."""
from __future__ import annotations

import copy
import json
from typing import Any

from .model import Graph, Node
from .simulator import SimulationState, _initial_state, _is_quiesced, _try_fire_node


def supports_schedule_search(graph: Graph) -> bool:
    pure = {"Input", "Output", "Merge", "Map", "Filter", "Route", "Fork", "Drop",
            "Buffer", "Delay", "Scan", "Feedback", "Reduce", "Window"}
    return all(kind == "Counter" for kind in graph.service_instances.values()) and all(
        node.kind in pure or node.kind.startswith("Join") or (
            node.kind == "ServiceCall" and node.metadata.get("method") == "inc"
            and graph.service_instances.get(node.metadata.get("service_id")) == node.metadata.get("service_type") == "Counter"
        ) for node in graph.nodes
    )


def _state_key(state: SimulationState) -> str:
    # These actors cannot inspect token identity. Every retained output is
    # already a prefix of its fixed target, so its length determines the prefix.
    return json.dumps((
        list(state.input_offsets.values()),
        [[token.value for token in channel.queue] for channel in state.channels.values()],
        [(node.initialized, node.accumulator, node.merge_next, node.firing_count,
          [token.value for token in node.storage]) for node in state.nodes.values()],
        [len(tokens) for tokens in state.outputs.values()],
        state.service_states,
    ), separators=(",", ":"))


def _merge_tree_paths(graph: Graph) -> dict[str, list[Node]] | None:
    arities = {"Input": 0, "Buffer": 1, "Merge": 2, "Output": 1}
    nodes = {node.id: node for node in graph.nodes}
    incoming = dict.fromkeys(nodes, 0)
    successor = {}
    for edge in graph.channels:
        source, target = edge.source.node, edge.target.node
        if edge.capacity < 1 or source in successor or source not in nodes or target not in nodes:
            return None
        successor[source] = target
        incoming[target] += 1
    if sum(node.kind == "Output" for node in graph.nodes) != 1 or any(
        incoming[node.id] != arities.get(node.kind) or (node.id in successor) != (node.kind != "Output")
        for node in graph.nodes
    ):
        return None
    paths = {}
    covered = set()
    for leaf in (node for node in graph.nodes if node.kind == "Input"):
        path = []
        seen = set()
        node = leaf
        while node.id not in seen:
            seen.add(node.id)
            path.append(node)
            if node.kind == "Buffer":
                path.append(node)  # The simulator stores, then forwards, the one word.
            if node.kind == "Output":
                break
            node = nodes[successor[node.id]]
        if path[-1].kind != "Output":
            return None
        paths[leaf.id] = path
        covered.update(seen)
    return paths if covered == nodes.keys() else None


def _assign_equal_heads(inputs: dict[str, list[str]], expected: list[str], limit: int) -> tuple[list[str] | None, str, int]:
    """Decide shuffle membership by consumed prefix lengths at independent leaves."""
    names = list(inputs)
    start = (0,) * len(names)
    parents = {start: None}
    pending = [start]
    limited = False
    while pending:
        offsets = pending.pop()
        index = sum(offsets)
        if index == len(expected):
            assignment = []
            while (edge := parents[offsets]) is not None:
                offsets, lane = edge
                assignment.append(names[lane])
            return assignment[::-1], "witness", len(parents)
        for lane, (name, offset) in enumerate(zip(names, offsets)):
            if offset == len(inputs[name]) or inputs[name][offset] != expected[index]:
                continue
            child = offsets[:lane] + (offset + 1,) + offsets[lane + 1:]
            if child in parents:
                continue
            if len(parents) >= limit:
                limited = True
                continue
            parents[child] = offsets, lane
            pending.append(child)
    return None, "state_limit" if limited else "unreachable", len(parents)


def _merge_tree_schedule(
    graph: Graph, state: SimulationState, target: dict[str, list[str]], state_limit: int,
) -> dict[str, Any] | None:
    if len(target) != 1 or state.program is not None or graph.service_instances:
        return None
    paths = _merge_tree_paths(graph)
    if not paths:
        return None
    port, expected = next(iter(target.items()))
    inputs = {name: [json.dumps(token.value) for token in state.input_tokens[name]] for name in paths}
    offsets = dict.fromkeys(paths, 0)
    unreachable = {"status": "unreachable", "strategy": "serial_merge_tree", "states": 1}
    if sum(map(len, inputs.values())) != len(expected):
        return unreachable
    leaves = []
    ambiguous = False
    prefix_states = 0
    for word in expected:
        candidates = [name for name, words in inputs.items()
                      if offsets[name] < len(words) and words[offsets[name]] == word]
        if not candidates:
            if not ambiguous:
                return unreachable
            assignment, status, prefix_states = _assign_equal_heads(inputs, expected, state_limit)
            if assignment is None:
                return {"status": status, "strategy": "merge_tree_prefixes", "states": prefix_states}
            leaves = assignment
            break
        ambiguous |= len(candidates) > 1
        leaf = candidates[0]
        leaves.append(leaf)
        offsets[leaf] += 1
    firings = []
    for leaf in leaves:
        for node in paths[leaf]:
            if not _try_fire_node(graph, state, node, {}, {}):
                raise RuntimeError(f"serial merge tree schedule blocked at {node.id}")
            state.nodes[node.id].firing_count += 1
            firings.append(node.id)
    if not _is_quiesced(graph, state) or [json.dumps(token.value) for token in state.outputs[port]] != expected:
        raise RuntimeError("serial merge tree replay disagrees with the observed trace")
    return {"status": "witness", "strategy": "merge_tree_prefixes" if prefix_states else "serial_merge_tree",
            "states": prefix_states or len(firings) + 1, "firings": firings}


def find_merge_schedule(
    graph: Graph, fixture: dict[str, Any], outputs: dict[str, list[Any]], *,
    final_services: dict[str, Any] | None = None, state_limit: int = 4096,
) -> dict[str, Any]:
    if not supports_schedule_search(graph):
        raise ValueError("schedule search requires supported dataflow actors and Counter services")
    initial = _initial_state(graph, fixture)
    final_services = {} if final_services is None else final_services
    if set(initial.outputs) != set(outputs) or set(initial.service_states) != set(final_services):
        return {"status": "unreachable", "states": 0}
    # Comparing JSON words also normalizes tuple payloads into their port encoding.
    target = {port: [json.dumps(word) for word in words] for port, words in outputs.items()}
    tree = _merge_tree_schedule(graph, initial, target, state_limit)
    if tree is not None:
        return tree
    initial_key = _state_key(initial)
    parents: dict[str, tuple[str, str] | None] = {initial_key: None}
    pending = [(initial_key, initial)]
    limited = False
    while pending:
        key, state = pending.pop()
        if _is_quiesced(graph, state):
            if state.service_states == final_services and all(len(tokens) == len(target[port]) for port, tokens in state.outputs.items()):
                path = []
                while (parent := parents[key]) is not None:
                    key, actor = parent
                    path.append(actor)
                return {"status": "witness", "states": len(parents), "firings": path[::-1]}
            continue
        for node in graph.nodes:
            # Fixture tokens are immutable in this fragment and shared across states.
            child = copy.deepcopy(state, {id(state.input_tokens): state.input_tokens})
            if not _try_fire_node(graph, child, node, {}, {}):
                continue
            child.nodes[node.id].firing_count += 1
            if node.kind == "Output":
                index = len(state.outputs[node.id])
                if index >= len(target[node.id]) or json.dumps(child.outputs[node.id][-1].value) != target[node.id][index]:
                    continue
            child_key = _state_key(child)
            if child_key in parents:
                continue
            if len(parents) >= state_limit:
                limited = True
                continue
            parents[child_key] = key, node.id
            pending.append((child_key, child))
    return {"status": "state_limit" if limited else "unreachable", "states": len(parents)}
