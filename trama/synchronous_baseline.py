from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import __version__
from .testcpu_reference import execute_testcpu_fixture_state
from .toolchain import runtime_metadata


BASELINE_LIMITATIONS = [
    "executable single-issue synchronous reference baseline, not generated RTL",
    "one architectural instruction per cycle; caches, stalls, and clock gating are not modeled",
    "functional and throughput comparability only; no calibrated area, power, or energy claim",
]


def evaluate_synchronous_baseline(fixture: dict[str, Any], simulation: dict[str, Any] | None, source_file: str, entry: str | None) -> dict[str, Any]:
    reference = execute_testcpu_fixture_state(fixture)
    cycles = int(reference["steps"])
    async_registers = ((simulation or {}).get("final_register_state") or {}).get("regs0")
    async_memory = ((simulation or {}).get("final_service_state") or {}).get("mem0")
    state_match = None if simulation is None else async_registers == reference["registers"] and (async_memory is None or async_memory == reference["memory"])
    return {"version": __version__, "source": source_file, "entry": entry, "kind": "synchronous_single_issue_reference", "instruction_count": cycles, "cycles": cycles, "cycles_per_instruction": 1.0 if cycles else None, "final_register_state": reference["registers"], "final_memory_state": reference["memory"], "reference_final_pc": reference["final_pc"], "async_state_match": state_match, "comparison_scope": "architectural final state only", "limitations": BASELINE_LIMITATIONS, "metadata": runtime_metadata(None, include_tools=False)}


def write_synchronous_baseline_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
