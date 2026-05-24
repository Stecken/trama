from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import __version__
from .model import Graph, Node
from .toolchain import runtime_metadata


DEFAULT_ENERGY_MODEL = {
    "map_fire_cost": 1.0,
    "filter_fire_cost": 1.0,
    "buffer_push_cost": 0.4,
    "buffer_pop_cost": 0.4,
    "join_fire_cost": 1.4,
    "fork_fire_cost": 1.2,
    "merge_fire_cost": 1.3,
    "service_call_cost": 2.0,
    "regfile_read_cost": 2.5,
    "regfile_write_cost": 3.0,
    "memory_read_cost": 3.5,
    "memory_write_cost": 4.0,
    "commit_cost": 0.8,
    "pipeline_stage_cost": 1.1,
    "input_output_cost": 0.2,
    "channel_transaction_cost": 0.05,
}


ENERGY_LIMITATIONS = [
    "energy values are abstract units, not calibrated joules",
    "weights are configurable placeholders for relative activity cost",
    "gate-level capacitance, voltage, physical timing, and glitches are not modeled",
    "future versions should consume VCD/SAIF and post-synthesis power reports",
]


def load_energy_model(path: Path | None = None) -> dict[str, float]:
    model = dict(DEFAULT_ENERGY_MODEL)
    if path is None:
        return model
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("energy model must be a JSON object")
    for key, value in raw.items():
        if key in model:
            model[key] = float(value)
    return model


def estimate_energy(
    graph: Graph,
    activity: dict[str, Any],
    source_file: str,
    entry: str | None,
    model: dict[str, float] | None = None,
) -> dict[str, Any]:
    weights = dict(DEFAULT_ENERGY_MODEL)
    if model:
        weights.update({key: float(value) for key, value in model.items() if key in weights})

    node_by_id = {node.id: node for node in graph.nodes}
    node_contributions: dict[str, float] = {}
    operator_contributions: dict[str, float] = defaultdict(float)

    node_counts = activity.get("node_firing_counts", {})
    for node_id, raw_count in node_counts.items():
        count = int(raw_count)
        node = node_by_id.get(node_id)
        cost = _node_fire_cost(node, weights)
        if node is not None and node.kind == "Buffer":
            cost = _buffer_cost(node_id, activity, weights)
        contribution = count * cost
        node_contributions[node_id] = contribution
        operator_contributions[node.kind if node is not None else "<unknown>"] += contribution

    channel_energy = (
        float(activity.get("total_channel_transactions", 0))
        * weights["channel_transaction_cost"]
    )
    regfile_read_energy = sum(
        node_contributions.get(node.id, 0.0)
        for node in graph.nodes
        if node.kind == "ReadOperands"
        or (
            node.kind == "ServiceCall"
            and node.metadata.get("service_type") == "RegFile"
            and node.metadata.get("method") == "read"
        )
    )
    regfile_write_energy = sum(
        node_contributions.get(node.id, 0.0)
        for node in graph.nodes
        if node.kind == "ServiceCall"
        and node.metadata.get("service_type") == "RegFile"
        and node.metadata.get("method") == "write"
    )
    memory_read_energy = int(activity.get("memory_reads", 0)) * weights["memory_read_cost"]
    memory_write_energy = int(activity.get("memory_writes", 0)) * weights["memory_write_cost"]
    commit_energy = sum(
        node_contributions.get(node.id, 0.0)
        for node in graph.nodes
        if node.kind == "Commit"
    )
    estimated_total = sum(node_contributions.values()) + channel_energy + memory_read_energy + memory_write_energy
    input_tokens = int(activity.get("total_input_tokens", 0))
    output_tokens = int(activity.get("total_output_tokens", 0))
    instruction_count = len(activity.get("node_firing_counts", {})) and _instruction_count(activity)

    return {
        "source": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "energy_model_used": weights,
        "estimated_total_energy_units": estimated_total,
        "energy_per_input_token": _ratio(estimated_total, input_tokens),
        "energy_per_output_token": _ratio(estimated_total, output_tokens),
        "energy_per_event": _ratio(estimated_total, input_tokens),
        "energy_per_instruction": _ratio(estimated_total, instruction_count),
        "node_energy_contributions": dict(sorted(node_contributions.items())),
        "operator_energy_contributions": dict(sorted(operator_contributions.items())),
        "regfile_read_energy_units": regfile_read_energy,
        "regfile_write_energy_units": regfile_write_energy,
        "memory_read_energy_units": memory_read_energy,
        "memory_write_energy_units": memory_write_energy,
        "commit_energy_units": commit_energy,
        "channel_transaction_energy_units": channel_energy,
        "top_contributing_nodes": _top_contributors(node_contributions),
        "assumptions": [
            "one node firing consumes the configured operator cost",
            "one channel produce/consume event consumes channel_transaction_cost",
            "RegFile read/write costs override generic service_call_cost",
            "Memory read/write costs are added from abstract memory traces",
        ],
        "limitations": ENERGY_LIMITATIONS,
        "metadata": runtime_metadata(None, include_tools=False),
    }


def write_energy_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _node_fire_cost(node: Node | None, weights: dict[str, float]) -> float:
    if node is None:
        return weights["map_fire_cost"]
    if node.kind == "Map":
        return weights["map_fire_cost"]
    if node.kind == "Filter":
        return weights["filter_fire_cost"]
    if node.kind == "Fork":
        return weights["fork_fire_cost"]
    if node.kind.startswith("Join"):
        return weights["join_fire_cost"]
    if node.kind == "Merge":
        return weights["merge_fire_cost"]
    if node.kind == "Commit":
        return weights["commit_cost"]
    if node.kind in {"Decode", "ReadOperands", "ExecuteAlu", "SpeculativeTag"}:
        if node.kind == "ReadOperands":
            return weights["regfile_read_cost"]
        return weights["pipeline_stage_cost"]
    if node.kind == "ServiceCall":
        if node.metadata.get("service_type") == "MemoryService":
            if node.metadata.get("method") == "write":
                return weights["memory_write_cost"]
            if node.metadata.get("method") == "read":
                return weights["memory_read_cost"]
        if node.metadata.get("service_type") == "RegFile":
            if node.metadata.get("method") == "write":
                return weights["regfile_write_cost"]
            if node.metadata.get("method") == "read":
                return weights["regfile_read_cost"]
        return weights["service_call_cost"]
    if node.kind in {"Input", "Output"}:
        return weights["input_output_cost"]
    return weights["map_fire_cost"]


def _buffer_cost(node_id: str, activity: dict[str, Any], weights: dict[str, float]) -> float:
    # The abstract simulator models push and pop as separate buffer firings when
    # storage changes; if occupancy stats are absent, use the average of both.
    stats = activity.get("buffer_occupancy_stats", {}).get(node_id)
    if not stats:
        return (weights["buffer_push_cost"] + weights["buffer_pop_cost"]) / 2.0
    return (weights["buffer_push_cost"] + weights["buffer_pop_cost"]) / 2.0


def _instruction_count(activity: dict[str, Any]) -> int:
    counts = activity.get("node_firing_counts", {})
    if "decode_0" in counts:
        return int(counts["decode_0"])
    return int(activity.get("total_input_tokens", 0))


def _ratio(numerator: float, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return numerator / denominator


def _top_contributors(contributions: dict[str, float], limit: int = 5) -> list[dict[str, Any]]:
    return [
        {"node": node_id, "energy_units": value}
        for node_id, value in sorted(contributions.items(), key=lambda item: item[1], reverse=True)[:limit]
    ]
