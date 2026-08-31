from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SCOPED_PROOFS = {
    "alu_total_function": "testcpu_alu_formal/PASS",
    "instruction_effect_selection": "testcpu_step_formal/PASS",
    "register_sequence_refinement": "testcpu_arch_state_formal/PASS",
    "memory_transition_invariant": "testcpu_memory_formal/PASS",
    "pc_branch_flush_function": "testcpu_control_formal/PASS",
    "bounded_async_progress_and_fairness": "async_progress_formal/PASS",
    "bundled_data_component_protocol": "bundled_data_formal/PASS",
}


def collect_scoped_formal_completeness(build_dir: Path) -> dict[str, Any]:
    included = {
        name: {
            "status": "passed" if (build_dir / relative).exists() else "missing",
            "evidence": str(build_dir / relative),
        }
        for name, relative in SCOPED_PROOFS.items()
    }
    full_formal_path = build_dir / "testcpu_formal" / "formal.json"
    full_formal = _read_json(full_formal_path)
    excluded = [
        {
            "obligation_id": item.get("obligation_id"),
            "reason": item.get("reason"),
            "category": "report_only",
        }
        for item in full_formal.get("report_only_obligations", [])
    ] + [
        {
            "obligation_id": item.get("obligation_id"),
            "reason": item.get("reason"),
            "category": "unsupported",
        }
        for item in full_formal.get("unsupported_obligations", [])
    ]
    complete = all(item["status"] == "passed" for item in included.values())
    return {
        "schema": 1,
        "status": "complete" if complete else "incomplete",
        "claim": "rtl_component_safety_state_refinement_bundled_data_protocol_and_bounded_progress_under_explicit_assumptions",
        "included_proofs": included,
        "included_report_only_obligations": 0,
        "included_unsupported_obligations": 0,
        "excluded_global_obligations": excluded,
        "full_design_formal_status": full_formal.get("status"),
        "full_design_formal_completeness": (full_formal.get("formal_completeness") or {}).get("status"),
        "limitations": [
            "complete applies only to the named component-level claim",
            "excluded obligations remain blockers for full CPU correctness, unbounded liveness and physical timing",
        ],
    }


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
