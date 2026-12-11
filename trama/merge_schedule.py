"""Find a complete TNet firing sequence for observed outputs and counter states."""
from __future__ import annotations

import copy
import json
from typing import Any

from .model import Graph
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
