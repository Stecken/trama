#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


ARTIFACTS = (
    "build/testcpu/simulation.json",
    "build/testcpu/testcpu_request.vcd",
    "build/testcpu/testcpu_request_result.json",
    "build/testcpu/reset_recovery.json",
    "build/testcpu/reset_recovery.vcd",
    "build/testcpu/traceability.json",
    "build/testcpu/commit_order_proof.json",
    "build/stream_backends/sync/comparison.json",
    "build/stream_backends/act/comparison.json",
    "build/scalar_stream_relation/proof.json",
    *(f"build/sync_fifo_{task}/PASS" for task in ("prove_one", "prove_three", "cover_three")),
    "build/testcpu_energy/activity.json",
    "build/testcpu_energy/energy.json",
    "build/testcpu_baseline/sync_baseline.json",
    "build/testcpu_baseline/sync_baseline.vcd",
    "build/testcpu_baseline/sync_baseline_stats.json",
    "build/testcpu_baseline/sync_baseline_fpga_report.json",
    "build/testcpu_baseline/sync_baseline_fpga.bin",
    "build/testcpu_baseline/sync_baseline_fpga_equivalence.vcd",
    "build/testcpu_baseline/sync_baseline_fpga_equivalence.log",
    "build/testcpu_program_fpga/fit.json",
    "build/testcpu_program_fpga/nextpnr.log",
    "build/testcpu_program_ecp5/route.json",
    "build/testcpu_program_ecp5/core.json",
    "build/testcpu_program_ecp5/core.sdf",
    "build/testcpu_program_ecp5/gate_equivalence.vcd",
    "build/testcpu_program_ecp5/gate_equivalence.log",
    "build/program_pair_ecp5/report.json",
    "build/program_pair_ecp5/comparison.log",
    *(f"build/program_pair_ecp5/{variant}/{name}" for variant in ("request", "baseline")
      for name in ("core.config", "route.json")),
    "build/testcpu_synth/asic/reports/synthesis.json",
    "build/testcpu_synth/asic/constraints/async_constraints.json",
    "build/testcpu_formal/formal.json",
    "build/testcpu_fuzz.json",
    "build/testcpu_comparison.json",
    "build/source_tnet_refinement.json",
    "build/tnet_rtl_refinement.json",
    "build/testcpu_tnet_commit_proof.json",
    "build/testcpu_alu_formal/PASS",
    "build/testcpu_step_formal/PASS",
    "build/testcpu_arch_state_formal/PASS",
    "build/testcpu_memory_formal/PASS",
    "build/testcpu_control_formal/PASS",
    "build/testcpu_program_formal/PASS",
    "build/testcpu_program_cover/PASS",
    "build/testcpu_program_cover/engine_0/trace0.vcd",
    "build/testcpu_program_cover/engine_0/trace1.vcd",
    "build/testcpu_program_sync_prove/PASS",
    "build/testcpu_program_sync_cover/PASS",
    *(f"build/testcpu_program_sync_cover/engine_0/trace{i}.vcd" for i in range(3)),
    "build/testcpu_program_gated_prove/PASS",
    "build/testcpu_program_gated_cover/PASS",
    *(f"build/testcpu_program_gated_cover/engine_0/trace{i}.vcd" for i in range(3)),
    "build/testcpu_program_reset_collision/engine_0/trace0.vcd",
    "build/testcpu_branch/testcpu_program_result.json",
    "build/testcpu_branch/testcpu_program.vcd",
    "build/testcpu_flush/testcpu_program_result.json",
    "build/testcpu_flush/testcpu_program.vcd",
    "build/testcpu_mixed/simulation.json",
    "build/testcpu_mixed/testcpu_program_result.json",
    "build/testcpu_mixed/testcpu_program.vcd",
    "build/testcpu_mixed/sync_baseline.json",
    "build/testcpu_mixed/sync_baseline.vcd",
    "build/testcpu_mixed/sync_baseline_stats.json",
    "build/testcpu_branch/testcpu_program_synth_stats.json",
    "build/async_progress_formal/PASS",
    "build/marked_progress.json",
    "build/scalar_dataflow_formal/PASS",
    "build/async_elastic_stage_prove/PASS",
    "build/async_elastic_stage_cover/PASS",
    "build/async_elastic_stage_prove_sr/PASS",
    "build/async_elastic_stage_cover_sr/PASS",
    *(f"build/async_recurrence_{task}_{operator}/PASS" for operator in
      ("scan", "feedback", "reduce", "singleton") for task in ("prove", "cover")),
    "build/async_merge2_transaction_prove/PASS",
    "build/async_merge2_transaction_cover/PASS",
    "build/async_merge_fifo_prove/PASS",
    "build/async_merge_fifo_cover/PASS",
    "build/async_graph_refinement/report.json",
    "build/fork_merge_reachability.json",
    *(f"build/fork_merge_cover_{policy}/PASS" for policy in ("fair", "left", "right")),
    "build/transactional_async/elastic.log",
    "build/transactional_async/handshake.log",
    "build/testcpu_hdl/equivalence.json",
    "build/bundled_data_formal/PASS",
    "build/scoped_formal_completeness.json",
    "build/lowering_certificates.json",
    "build/benchmark_suite.json",
    "build/openroad/evidence.json",
    "build/openroad/measurements/scalar_sky130_pvt/report.json",
)


def collect_manifest(root: Path = Path(".")) -> dict[str, Any]:
    hashes: dict[str, dict[str, Any]] = {}
    for relative in ARTIFACTS:
        path = root / relative
        if path.exists():
            content = path.read_bytes()
            hashes[relative] = {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
        else:
            hashes[relative] = {"sha256": None, "bytes": 0}
    fuzz = _read_json(root / "build/testcpu_fuzz.json")
    formal = _read_json(root / "build/testcpu_formal/formal.json")
    synthesis = _read_json(root / "build/testcpu_synth/asic/reports/synthesis.json")
    return {
        "schema": 1,
        "git_commit": _git(root, "rev-parse", "HEAD"),
        "git_dirty": bool(_git(root, "status", "--porcelain")),
        "docker_eda_image_tag": "trama-eda:2026-08-30",
        "fuzz_seed": fuzz.get("seed"),
        "formal_tool_versions": {
            "selected_tool": formal.get("selected_tool"),
            "tool_version": formal.get("tool_version"),
            "solver": formal.get("solver"),
            "compatibility": formal.get("formal_toolchain_compatibility"),
        },
        "synthesis_tool_versions": synthesis.get("tool_versions", {}),
        "artifact_hashes": hashes,
    }


def write_manifest(path: Path, result: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    path = Path("build/reproduction_manifest.json")
    write_manifest(path, collect_manifest())
    print(f"reproduction manifest: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
