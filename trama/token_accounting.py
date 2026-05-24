from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import __version__
from .contracts import primitive_for_node
from .model import Graph, Node


def token_accounting_for_graph(
    graph: Graph,
    *,
    source_file: str | None = None,
    entry: str | None = None,
) -> dict[str, Any]:
    instances = [_account_for_node(node) for node in graph.nodes]
    summary = {
        "total_instances": len(instances),
        "conservative_instances": _count(instances, "conservative"),
        "duplicating_instances": _count(instances, "duplicating"),
        "filtering_instances": _count(instances, "filtering"),
        "joining_instances": _count(instances, "joining"),
        "merging_instances": _count(instances, "merging"),
        "source_instances": _count(instances, "source"),
        "sink_instances": _count(instances, "sink"),
        "discarding_instances": _count(instances, "discarding"),
    }
    return {
        "design": graph.name,
        "entry": entry or graph.function,
        "source_file": source_file,
        "trama_version": __version__,
        "summary": summary,
        "instances": instances,
        "limitations": [
            "token accounting is static and structural in v1.6",
            "dynamic predicate, arbitration, and environment behavior are not fully proven by this analysis",
            "effect and service calls are counted as token-conservative unless their node metadata says otherwise",
        ],
    }


def write_token_accounting_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _account_for_node(node: Node) -> dict[str, Any]:
    primitive = primitive_for_node(node)
    inputs = _ports(node.inputs, "in")
    outputs = _ports(node.outputs, "out")
    consumed = {port: "1 per firing" for port in inputs}
    produced = {port: "1 per firing" for port in outputs}
    classification = "conservative"
    token_ratio = f"{len(inputs)}:{len(outputs)}"
    static_conservation = "conservative"
    notes: list[str] = []

    if primitive == "source":
        classification = "source"
        token_ratio = "external:1"
        consumed = {}
        static_conservation = "external_producer"
    elif primitive == "sink":
        classification = "sink"
        token_ratio = "1:external"
        produced = {}
        static_conservation = "external_consumer"
    elif primitive == "fork2":
        classification = "duplicating"
        token_ratio = "1:2"
        static_conservation = "declared_duplication"
    elif primitive in {"filter"}:
        classification = "filtering"
        token_ratio = "1:0..1"
        produced = {port: "0 or 1 per firing" for port in outputs}
        static_conservation = "may_discard_by_predicate"
    elif primitive == "drop":
        classification = "discarding"
        token_ratio = "1:0"
        produced = {}
        static_conservation = "declared_discard"
    elif primitive in {"join2", "join3"}:
        classification = "joining"
        token_ratio = f"{len(inputs)}:1"
        static_conservation = "declared_join"
    elif primitive == "merge2":
        classification = "merging"
        token_ratio = "2x1:1"
        consumed = {port: "0 or 1 selected per firing" for port in inputs}
        static_conservation = "declared_merge"
        policy = node.metadata.get("policy")
        if policy:
            notes.append(f"policy={policy}")
    elif primitive in {"buffer", "fifo", "delay", "map", "function_unit", "route", "arbiter"}:
        classification = "conservative"
        static_conservation = "one_to_one" if len(inputs) == len(outputs) == 1 else "bounded_control"

    if primitive == "buffer":
        depth = node.metadata.get("depth")
        if depth is not None:
            notes.append(f"depth={depth}")

    return {
        "id": node.id,
        "node_kind": node.kind,
        "primitive": primitive,
        "classification": classification,
        "consumed_token_counts_per_input": consumed,
        "produced_token_counts_per_output": produced,
        "token_ratio": token_ratio,
        "static_conservation": static_conservation,
        "notes": notes,
    }


def _ports(ports: list[str], default_prefix: str) -> list[str]:
    if ports:
        return list(ports)
    return [default_prefix]


def _count(instances: list[dict[str, Any]], classification: str) -> int:
    return sum(1 for item in instances if item.get("classification") == classification)
