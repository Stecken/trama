from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .model import Graph
from .obligations import list_obligations_for_graph


def build_traceability_matrix(
    graph: Graph,
    report_text: str,
    properties_text: str,
    simulation: dict[str, Any] | None,
    formal_result: dict[str, Any] | None,
) -> dict[str, Any]:
    trace_entries = (simulation or {}).get("trace", [])
    trace_available = bool(trace_entries)
    fired_nodes = {str(entry.get("fired_node")) for entry in trace_entries}
    formal_categories = (formal_result or {}).get("obligation_categories") or {}
    formal_lookup: dict[tuple[str, str], str] = {}
    for category, entries in formal_categories.items():
        for entry in entries or []:
            formal_lookup[(str(entry.get("node_id")), str(entry.get("obligation_id")))] = category
    rows: list[dict[str, Any]] = []
    for node_id, specs in list_obligations_for_graph(graph).items():
        node = next(node for node in graph.nodes if node.id == node_id)
        for spec in specs:
            source_file = node.metadata.get("source_file")
            source_span = node.metadata.get("source_span")
            row = {
                "node_id": node_id,
                "semantic_version": spec.semantic_version,
                "obligation_id": spec.obligation_id,
                "source_file": source_file,
                "source_span": source_span,
                "source_origin_present": bool(source_file and isinstance(source_span, list) and len(source_span) == 2),
                "registry_present": True,
                "report_present": spec.obligation_id in report_text,
                "sva_present": f"TRAMA_OBLIGATION: {spec.obligation_id}" in properties_text and f"// node: {node_id}" in properties_text,
                "simulator_check": spec.simulator_check_name,
                "node_observed_in_trace": None if not trace_available else node_id in fired_nodes,
                "expected_formal_status": spec.formal_status,
                "formal_result_category": formal_lookup.get((node_id, spec.obligation_id), "not_run" if formal_result is None else "unclassified"),
            }
            row["aligned"] = bool(row["source_origin_present"] and row["report_present"] and row["sva_present"] and (not trace_available or row["node_observed_in_trace"]))
            rows.append(row)
    return {
        "status": "passed" if rows and all(row["aligned"] for row in rows) else "failed",
        "rows": rows,
        "summary": {
            "total": len(rows),
            "aligned": sum(bool(row["aligned"]) for row in rows),
            "misaligned": sum(not bool(row["aligned"]) for row in rows),
        },
        "scope": "source origin is currently function-level; per-expression spans remain future diagnostic work",
    }


def write_traceability_matrix(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
