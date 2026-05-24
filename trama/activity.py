from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from . import __version__
from .diagnostics import TramaError
from .model import Graph
from .simulator import SimulationResult
from .toolchain import runtime_metadata


ACTIVITY_LIMITATIONS = [
    "activity is estimated from abstract TNet simulation events",
    "VCD toggle counts are optional and not required for v1.4",
    "channel transactions count abstract token movement, not physical wire toggles",
    "idle activity is reported only as a structural estimate",
]


class ActivityError(TramaError):
    pass


def evaluate_activity(
    graph: Graph,
    simulation: SimulationResult | dict[str, Any],
    source_file: str,
    entry: str | None,
    vcd_path: Path | None = None,
) -> dict[str, Any]:
    sim = _simulation_dict(simulation)
    trace = sim.get("trace") or []
    if not trace:
        raise ActivityError(
            "activity evaluation requires simulation trace entries; "
            "rerun with --simulate and --activity or pass --trace"
        )

    node_kinds = {node.id: node.kind for node in graph.nodes}
    channel_produced: Counter[str] = Counter()
    channel_consumed: Counter[str] = Counter()
    buffer_samples: dict[str, list[int]] = defaultdict(list)
    service_calls: Counter[str] = Counter()
    merge_decisions: dict[str, Counter[str]] = defaultdict(Counter)
    produced_tokens = 0
    consumed_tokens = 0

    for item in trace:
        fired_node = str(item.get("fired_node", ""))
        for token in item.get("consumed_tokens", []) or []:
            channel = str(token.get("channel"))
            consumed_tokens += 1
            if channel != "<external output>":
                channel_consumed[channel] += 1
        for token in item.get("produced_tokens", []) or []:
            channel = str(token.get("channel"))
            produced_tokens += 1
            if channel != "<external output>":
                channel_produced[channel] += 1
        occupancy = item.get("buffer_occupancy")
        if isinstance(occupancy, dict):
            buffer_samples[fired_node].append(int(occupancy.get("before", 0)))
            buffer_samples[fired_node].append(int(occupancy.get("after", 0)))
        service_call = item.get("service_call")
        if isinstance(service_call, dict):
            service_id = service_call.get("service_id", "<unknown>")
            method = service_call.get("method", "<unknown>")
            service_calls[f"{service_id}.{method}"] += 1
        merge_decision = item.get("merge_decision")
        if merge_decision:
            merge_decisions[fired_node][str(merge_decision)] += 1

    channel_ids = sorted(
        set(channel_produced) | set(channel_consumed) | {channel.id for channel in graph.channels}
    )
    channel_transactions = {
        channel_id: {
            "produced": channel_produced[channel_id],
            "consumed": channel_consumed[channel_id],
            "transfers": max(channel_produced[channel_id], channel_consumed[channel_id]),
        }
        for channel_id in channel_ids
    }

    buffer_occupancy_stats = {
        node_id: {
            "samples": len(samples),
            "min": min(samples),
            "max": max(samples),
            "average": sum(samples) / len(samples),
        }
        for node_id, samples in sorted(buffer_samples.items())
        if samples
    }

    total_node_firings = sum(int(value) for value in sim.get("node_firing_counts", {}).values())
    total_channel_transactions = sum(
        item["produced"] + item["consumed"] for item in channel_transactions.values()
    )
    input_tokens = sum(int(value) for value in sim.get("consumed_input_counts", {}).values())
    output_tokens = sum(int(value) for value in sim.get("produced_output_counts", {}).values())
    memory_call_trace = sim.get("memory_call_trace") or []
    memory_read_trace = sim.get("memory_read_trace") or []
    memory_write_trace = sim.get("memory_write_trace") or []
    trace_service_call_keys = set(service_calls)
    for item in memory_call_trace:
        if isinstance(item, dict):
            service_id = item.get("service_id", "mem0")
            method = item.get("method", "<unknown>")
            key = f"{service_id}.{method}"
            if key not in trace_service_call_keys:
                service_calls[key] += 1
    service_call_total = sum(service_calls.values())
    idle_activity_estimate = max(
        0,
        int(sim.get("step_count", 0)) * max(1, len(graph.nodes)) - total_node_firings,
    )
    approximate_switching_activity = (
        total_node_firings
        + total_channel_transactions
        + service_call_total
        + sum(stats["max"] for stats in buffer_occupancy_stats.values())
    )

    vcd_activity = parse_vcd_activity(vcd_path) if vcd_path else _vcd_unavailable("no VCD provided")

    return {
        "source": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "node_firing_counts": dict(sorted(sim.get("node_firing_counts", {}).items())),
        "node_kinds": dict(sorted(node_kinds.items())),
        "channel_transaction_counts": channel_transactions,
        "buffer_occupancy_stats": buffer_occupancy_stats,
        "service_calls": dict(sorted(service_calls.items())),
        "memory_reads": len(memory_read_trace),
        "memory_writes": len(memory_write_trace),
        "memory_call_trace_length": len(memory_call_trace),
        "merge_decisions": {
            node_id: dict(sorted(counter.items()))
            for node_id, counter in sorted(merge_decisions.items())
        },
        "total_tokens_consumed": consumed_tokens,
        "total_tokens_produced": produced_tokens,
        "total_input_tokens": input_tokens,
        "total_output_tokens": output_tokens,
        "total_node_firings": total_node_firings,
        "total_channel_transactions": total_channel_transactions,
        "trace_length": len(trace),
        "idle_activity_estimate": idle_activity_estimate,
        "estimated_activity_score": approximate_switching_activity,
        "vcd_activity": vcd_activity,
        "limitations": ACTIVITY_LIMITATIONS,
        "metadata": runtime_metadata(None, include_tools=False),
    }


def parse_vcd_activity(path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return _vcd_unavailable("VCD file unavailable")

    identifiers: dict[str, str] = {}
    toggles: Counter[str] = Counter()
    values: dict[str, str] = {}
    try:
        for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("$var"):
                parts = line.split()
                if len(parts) >= 5:
                    identifiers[parts[3]] = parts[4]
                continue
            change = _parse_vcd_change(line)
            if change is None:
                continue
            ident, value = change
            if ident in values and values[ident] != value:
                toggles[identifiers.get(ident, ident)] += 1
            values[ident] = value
    except OSError as exc:
        return _vcd_unavailable(str(exc))

    return {
        "status": "parsed",
        "signals": len(identifiers),
        "toggle_counts": dict(sorted(toggles.items())),
        "total_toggles": sum(toggles.values()),
    }


def write_activity_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _simulation_dict(simulation: SimulationResult | dict[str, Any]) -> dict[str, Any]:
    if isinstance(simulation, SimulationResult):
        return simulation.to_dict()
    return simulation


def _parse_vcd_change(line: str) -> tuple[str, str] | None:
    if line[0] in {"0", "1", "x", "X", "z", "Z"} and len(line) > 1:
        return line[1:], line[0]
    if line[0] in {"b", "B", "r", "R"}:
        parts = line.split()
        if len(parts) == 2:
            return parts[1], parts[0]
    return None


def _vcd_unavailable(reason: str) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "reason": reason,
        "toggle_counts": {},
        "total_toggles": 0,
    }
