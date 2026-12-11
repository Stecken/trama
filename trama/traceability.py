from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from .model import Graph, Node
from .obligations import list_obligations_for_graph
from .progress import join_rate_contracts


def _bounded_runs(node: Node, obligation: str, formal: dict) -> list[dict]:
    runs = []
    for group in ("service_harnesses", "pipeline_harnesses", "effect_harnesses", "commit_harnesses"):
        for harness in formal.get(group, []):
            if obligation not in harness.get("checked_properties", []):
                continue
            nodes = [name for key, names in harness.items() if key.endswith("_nodes") for name in names]
            if node.id not in nodes and node.metadata.get("service_id") not in harness.get("service_ids", []):
                continue
            runs.append({"file": harness["sby_file"], "status": harness["status"],
                         "depth": formal.get("formal_depth"), "model": harness.get("bounded_model")})
    return runs


def build_traceability_matrix(
    graph: Graph,
    report_text: str,
    properties_text: str,
    simulation: dict[str, Any] | None,
    formal_result: dict[str, Any] | None,
    *, commit_proof: dict[str, Any] | None = None,
) -> dict[str, Any]:
    trace_entries = (simulation or {}).get("trace", [])
    trace_available = bool(trace_entries)
    fired_nodes = {str(entry.get("fired_node")) for entry in trace_entries}
    formal = formal_result or {}
    report_section = report_text.partition("Property Obligations By Node:\n")[2].split("\n\n", 1)[0]
    reported = {(node, item.strip()) for node, items in re.findall(r"^  (\S+): (.+)$", report_section, re.M)
                for item in items.split(",")}
    formal_lookup = {(entry["node_id"], entry["obligation_id"]): category
                     for category in ("checked_properties", "report_only_obligations", "placeholder_obligations",
                                      "unsupported_obligations", "covered_properties", "assumed_properties")
                     for entry in formal.get(category, []) if isinstance(entry, dict) and "node_id" in entry and "obligation_id" in entry}
    blocks = {}
    for match in re.finditer(r"// TRAMA_OBLIGATION: (\w+)(.*?)(?=// TRAMA_OBLIGATION:|\Z)", properties_text, re.S):
        owner = re.search(r"// node: (\S+)", match[2])
        if owner:
            blocks[owner[1], match[1]] = match[2]
    rows: list[dict[str, Any]] = []
    for node_id, specs in list_obligations_for_graph(graph).items():
        node = next(node for node in graph.nodes if node.id == node_id)
        for spec in specs:
            source_file = node.metadata.get("source_file")
            source_span = node.metadata.get("source_span")
            key = node_id, spec.obligation_id
            block = blocks.get(key, "")
            emitted = re.search(r"^\s*(assert|assume|cover) property\s*\(", block, re.M)
            runs = _bounded_runs(node, spec.obligation_id, formal)
            status = "Unknown"
            if spec.severity == "assume":
                status = "Assumed"
            elif emitted and emitted[1] == "assert" and all(r["status"] == "passed" for r in runs):
                status = "Generated"  # The separate bounded model cannot discharge the full assertion.
            row = {
                "node_id": node_id,
                "semantic_version": spec.semantic_version,
                "obligation_id": spec.obligation_id,
                "source_file": source_file,
                "source_span": source_span,
                "source_origin_present": bool(source_file and isinstance(source_span, list) and len(source_span) == 2),
                "registry_present": True,
                "report_present": key in reported,
                "sva_present": bool(block),
                "guarantee": status,
                "emitted_statement": emitted[1] if emitted else None,
                "bounded_harnesses": runs,
                "simulator_check": spec.simulator_check_name,
                "node_observed_in_trace": None if not trace_available else node_id in fired_nodes,
                "expected_formal_status": spec.formal_status,
                "formal_result_category": formal_lookup.get(key, "not_run" if formal_result is None else "unclassified"),
            }
            row["aligned"] = bool(row["source_origin_present"] and row["report_present"] and row["sva_present"] and (not trace_available or row["node_observed_in_trace"]))
            rows.append(row)
    graph_guarantees = [
        {"property": "join_inputs_have_equal_total_counts", "node": join["node"],
         "guarantee": "Proved" if join["status"] == "equal_by_construction" else "Unknown",
         "scope": "cardinalities in a complete finite TNet run", "evidence": join}
        for join in join_rate_contracts(graph)
    ]
    if graph.channels:
        graph_guarantees.append({"property": "bundled_data_stable_at_capture", "guarantee": "Assumed",
                                 "scope": "physical timing at each bundled-data receiver"})
    for node in graph.nodes:
        if node.kind == "Commit" and node.metadata.get("demonstrator") == "TestCPU":
            graph_guarantees.append({
                "property": "canceled fetches cannot commit and commits consume the oldest live ID",
                "scope": "executable TestCPU TNet commit window", "node": node.id,
                "guarantee": "Proved" if commit_proof and commit_proof["status"] == "passed" else "Unknown",
                "evidence": "commit_order_proof.json" if commit_proof is not None else None,
            })
    return {
        "status": "passed" if rows and all(row["aligned"] for row in rows) else "failed",
        "rows": rows,
        "graph_guarantees": graph_guarantees,
        "fixture_progress": None if simulation is None else {
            field: simulation.get(field) for field in ("quiesced", "stuck", "max_steps_reached")
        },
        "summary": {
            "total": len(rows),
            "aligned": sum(bool(row["aligned"]) for row in rows),
            "misaligned": sum(not bool(row["aligned"]) for row in rows),
            "guarantees": dict(Counter(r["guarantee"] for r in [*rows, *graph_guarantees])),
        },
        "scope": "source origin is currently function-level; per-expression spans remain future diagnostic work",
    }


def write_traceability_matrix(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
