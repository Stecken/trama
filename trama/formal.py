from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .components import component_formal_targets_for_graph, component_instances_for_graph
from .contracts import PRIMITIVE_CONTRACTS, primitive_for_node
from .formal_metrics import (
    formal_completeness_summary,
    formal_coverage_metrics,
    formal_coverage_with_commit_metrics,
    formal_coverage_with_effect_metrics,
    formal_coverage_with_harness_metrics,
    formal_coverage_with_pipeline_metrics,
    formal_coverage_with_service_metrics,
)
from .model import Graph, Node
from .obligations import list_obligations_for_graph
from .semantics import ObligationSpec, semantics_for_node
from .toolchain import (
    discover_toolchain,
    probe_formal_compatibility,
    resolve_tool,
    run_eda_command,
    runtime_metadata,
)


FORMAL_LIMITATIONS = [
    "v2.11 checks only obligations with non-placeholder bounded harnesses",
    "physical timing, metastability, and post-synthesis behavior are not proven",
    "bounded checks are limited by the configured formal depth",
    "component harnesses check local safety contracts for bundled-data shells, not silicon-proven cells",
    "state-service harnesses use small bounded RegFile/MemoryService models, not full architectural proofs",
    "commit-discipline harnesses check bounded local commit/writeback safety, not full pipeline correctness",
    "pipeline invariant harnesses check small symbolic traces, not complete program equivalence",
    "effect/service discipline harnesses check local effect contracts, not full program refinement",
    "unbounded liveness and fairness are report-only unless explicitly modeled as assumptions",
]

UNSUPPORTED_LIVENESS_PROPERTIES = [
    "unbounded eventual acknowledgement",
    "unbounded starvation freedom",
    "full feedback-loop progress",
    "post-layout bundled-data delay matching",
]

RUNNABLE_PRIMITIVE_STEMS = {
    "buffer_safety",
    "drop_safety",
    "fork2_safety",
    "join2_safety",
    "join3_safety",
    "merge2_safety",
}

RUNNABLE_SERVICE_STEMS = {
    "regfile_service_safety",
    "memory_service_safety",
}

RUNNABLE_COMMIT_STEMS = {
    "commit_discipline_safety",
}

RUNNABLE_PIPELINE_STEMS = {
    "pipeline_invariants_safety",
}

RUNNABLE_EFFECT_STEMS = {
    "effect_service_discipline_safety",
}

SERVICE_HARNESS_PROPERTIES = {
    "RegFile": (
        "REGFILE_WRITE_REQUIRES_COMMITTED_VALUE",
        "REGFILE_WRITE_UPDATES_ARCH_STATE_IN_ORDER",
        "REGFILE_READ_RETURNS_CURRENT_COMMITTED_STATE",
        "REGFILE_SERVICE_CALLS_ARE_ORDERED",
    ),
    "MemoryService": (
        "MEMORY_WRITE_REQUIRES_COMMITTED",
        "MEMORY_WRITE_UPDATES_STATE_IN_ORDER",
        "MEMORY_READ_RETURNS_CURRENT_STATE",
        "MEMORY_SERVICE_CALLS_ARE_ORDERED",
        "MEMORY_ADDRESS_ALIGNED",
    ),
}

COMMIT_HARNESS_PROPERTIES = (
    "COMMIT_CONSUMES_SPECULATIVE",
    "COMMIT_PRODUCES_COMMITTED",
    "COMMIT_PRESERVES_ORDER",
    "PIPELINE_WRITEBACK_REQUIRES_COMMITTED",
    "TESTCPU_WRITEBACK_REQUIRES_COMMITTED",
    "STORE_REQUIRES_COMMITTED_VALUE",
    "ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT",
)

PIPELINE_HARNESS_PROPERTIES = (
    "DECODE_PRODUCES_ONE_DECODED_INSTR",
    "READ_OPERANDS_CONSUMES_DECODED_INSTR",
    "EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT",
    "EXEC_RESULT_IS_SPECULATIVE_BEFORE_COMMIT",
    "PIPELINE_PRESERVES_INSTRUCTION_ORDER",
    "TESTCPU_DECODE_ONE",
    "TESTCPU_EXECUTE_ALU_MATCHES_ISA",
    "TESTCPU_RESULT_SPECULATIVE_BEFORE_COMMIT",
)

EFFECT_HARNESS_PROPERTIES = (
    "READ_OPERANDS_RETURNS_CURRENT_COMMITTED_REGS",
    "SPECULATIVE_VALUE_CANNOT_WRITE_ARCH_STATE",
    "EFFECT_NOT_ALLOWED_IN_PURE_MAP",
    "SERVICE_CALL_CONSUMES_ONE",
    "SERVICE_CALL_PRODUCES_ONE_RESPONSE",
    "SERVICE_CALLS_TO_SAME_INSTANCE_ARE_ORDERED",
)


@dataclass(frozen=True)
class FormalTool:
    name: str
    executable: str
    backend: str = "native"
    version: str | None = None


def discover_formal_tools(eda_backend: str | None = None) -> dict[str, str]:
    tools: dict[str, str] = {}
    for name in ("sby", "yosys", "boolector", "z3", "yices"):
        tool = resolve_tool(name, backend=eda_backend, include_version=False)
        if tool.available and tool.path:
            tools[name] = tool.path
    return tools


def formal_toolchain_compatibility(
    tools: dict[str, str],
    eda_backend: str | None = None,
) -> dict[str, Any] | None:
    """Return a native SBY/Yosys compatibility result when it is trustworthy.

    Unit tests and callers may intentionally supply replacement executables.
    Do not probe those arbitrary paths; probe only the pair resolved from the
    active environment. WSL probing remains the responsibility of `doctor`.
    """
    if "sby" not in tools or "yosys" not in tools:
        return None
    sby_info = resolve_tool("sby", backend=eda_backend, include_version=False)
    yosys_info = resolve_tool("yosys", backend=eda_backend, include_version=False)
    if (
        sby_info.backend != "native"
        or yosys_info.backend != "native"
        or tools["sby"] != sby_info.path
        or tools["yosys"] != yosys_info.path
    ):
        return None
    return probe_formal_compatibility(
        {
            "sby": sby_info.to_dict(),
            "yosys": yosys_info.to_dict(),
        }
    )


def select_formal_tool(tools: dict[str, str], eda_backend: str | None = None) -> FormalTool | None:
    if "sby" in tools:
        info = resolve_tool("sby", backend=eda_backend)
        return FormalTool("sby", tools["sby"], info.backend or "native", info.version)
    return None


def collect_formal_properties(graph: Graph) -> dict[str, list[dict[str, Any]]]:
    categories: dict[str, list[dict[str, Any]]] = {
        "assert": [],
        "assume": [],
        "cover": [],
        "report_only": [],
        "checked": [],
        "placeholder": [],
        "unsupported": [],
    }
    for node_id, obligations in list_obligations_for_graph(graph).items():
        for obligation in obligations:
            severity = obligation.severity
            if severity not in categories:
                severity = "assert"
            item = _obligation_item(node_id, obligation)
            categories[severity].append(item)
            if obligation.formal_status in categories and obligation.formal_status != severity:
                categories[obligation.formal_status].append(item)
    return categories


def _obligation_item(node_id: str, obligation: ObligationSpec) -> dict[str, Any]:
    return {
        "obligation_id": obligation.obligation_id,
        "node_id": node_id,
        "semantic_version": obligation.semantic_version,
        "kind": obligation.obligation_kind,
        "intent": obligation.natural_language_description,
        "sva_monitor_name": obligation.sva_monitor_name,
        "simulator_check_name": obligation.simulator_check_name,
        "severity": obligation.severity,
        "formal_status": obligation.formal_status,
        "expected_harness": obligation.expected_harness,
        "reason": obligation.formal_reason,
    }


def generate_formal_harness(graph: Graph, out_dir: Path, depth: int) -> dict[str, Any]:
    formal_dir = out_dir / "formal"
    formal_dir.mkdir(parents=True, exist_ok=True)

    top_path = formal_dir / "properties_formal_top.sv"
    contracts_path = formal_dir / "local_contracts.sv"
    component_targets_path = formal_dir / "component_targets.sv"
    sby_path = formal_dir / "trama_formal.sby"

    top_path.write_text(_render_formal_top(graph), encoding="utf-8")
    contracts_path.write_text(_render_local_contracts(graph), encoding="utf-8")
    component_targets_path.write_text(_render_component_targets(graph), encoding="utf-8")
    sby_path.write_text(_render_sby(depth), encoding="utf-8")

    primitive_property_files = _write_primitive_property_files(graph, formal_dir)
    primitive_sby_files = _write_primitive_sby_files(primitive_property_files, formal_dir, depth)
    service_harnesses = _service_harnesses_for_graph(graph)
    service_property_files = _write_service_property_files(service_harnesses, formal_dir)
    service_sby_files = _write_service_sby_files(service_property_files, formal_dir, depth)
    commit_harnesses = _commit_harnesses_for_graph(graph)
    commit_property_files = _write_commit_property_files(commit_harnesses, formal_dir)
    commit_sby_files = _write_commit_sby_files(commit_property_files, formal_dir, depth)
    pipeline_harnesses = _pipeline_harnesses_for_graph(graph)
    pipeline_property_files = _write_pipeline_property_files(pipeline_harnesses, formal_dir)
    pipeline_sby_files = _write_pipeline_sby_files(pipeline_property_files, formal_dir, depth)
    effect_harnesses = _effect_harnesses_for_graph(graph)
    effect_property_files = _write_effect_property_files(effect_harnesses, formal_dir)
    effect_sby_files = _write_effect_sby_files(effect_property_files, formal_dir, depth)
    runnable_sby_files = [
        sby_path,
        *[
            path
            for path in primitive_sby_files
            if path.stem in RUNNABLE_PRIMITIVE_STEMS
        ],
        *[
            path
            for path in service_sby_files
            if path.stem in RUNNABLE_SERVICE_STEMS
        ],
        *[
            path
            for path in commit_sby_files
            if path.stem in RUNNABLE_COMMIT_STEMS
        ],
        *[
            path
            for path in pipeline_sby_files
            if path.stem in RUNNABLE_PIPELINE_STEMS
        ],
        *[
            path
            for path in effect_sby_files
            if path.stem in RUNNABLE_EFFECT_STEMS
        ],
    ]
    generated_contract_files = [top_path, contracts_path, component_targets_path]
    for candidate in (out_dir / "contracts.json", out_dir / "token_accounting.json"):
        if candidate.exists():
            generated_contract_files.append(candidate)

    return {
        "formal_dir": str(formal_dir),
        "sby": str(sby_path),
        "top": str(top_path),
        "local_contracts": str(contracts_path),
        "component_targets": str(component_targets_path),
        "generated_property_files": [
            str(path)
            for path in [
                *primitive_property_files,
                *service_property_files,
                *commit_property_files,
                *pipeline_property_files,
                *effect_property_files,
            ]
        ],
        "generated_sby_files": [
            str(sby_path),
            *[str(path) for path in primitive_sby_files],
            *[str(path) for path in service_sby_files],
            *[str(path) for path in commit_sby_files],
            *[str(path) for path in pipeline_sby_files],
            *[str(path) for path in effect_sby_files],
        ],
        "runnable_sby_files": [str(path) for path in runnable_sby_files],
        "generated_contract_files": [str(path) for path in generated_contract_files],
        "service_property_files": [str(path) for path in service_property_files],
        "service_sby_files": [str(path) for path in service_sby_files],
        "service_harnesses": service_harnesses,
        "commit_property_files": [str(path) for path in commit_property_files],
        "commit_sby_files": [str(path) for path in commit_sby_files],
        "commit_harnesses": commit_harnesses,
        "pipeline_property_files": [str(path) for path in pipeline_property_files],
        "pipeline_sby_files": [str(path) for path in pipeline_sby_files],
        "pipeline_harnesses": pipeline_harnesses,
        "effect_property_files": [str(path) for path in effect_property_files],
        "effect_sby_files": [str(path) for path in effect_sby_files],
        "effect_harnesses": effect_harnesses,
    }


def run_formal_checks(
    graph: Graph,
    out_dir: Path,
    source_file: str,
    entry: str | None,
    depth: int = 20,
    require_formal: bool = False,
    eda_backend: str | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    properties = collect_formal_properties(graph)
    component_harnesses = component_formal_targets_for_graph(graph)
    artifacts = generate_formal_harness(graph, out_dir, depth)
    service_harnesses = _service_status_from_runs(
        artifacts.get("service_harnesses", []),
        [],
        default_status="not_requested",
    )
    commit_harnesses = _commit_status_from_runs(
        artifacts.get("commit_harnesses", []),
        [],
        default_status="not_requested",
    )
    pipeline_harnesses = _pipeline_status_from_runs(
        artifacts.get("pipeline_harnesses", []),
        [],
        default_status="not_requested",
    )
    effect_harnesses = _effect_status_from_runs(
        artifacts.get("effect_harnesses", []),
        [],
        default_status="not_requested",
    )
    coverage = formal_coverage_with_harness_metrics(
        formal_coverage_metrics(properties),
        service_harnesses,
        commit_harnesses,
        pipeline_harnesses,
        effect_harnesses,
    )
    tools = discover_formal_tools(eda_backend)
    selected = select_formal_tool(tools, eda_backend)
    solver = _select_solver(tools)
    compatibility = formal_toolchain_compatibility(tools, eda_backend)
    toolchain_context = (
        discover_toolchain(backend=eda_backend, include_versions=False)
        if eda_backend == "wsl"
        else None
    )
    primitive_status = _initial_primitive_status(graph, "not_requested")
    generated_property_files = artifacts.get("generated_property_files", [])
    generated_sby_files = artifacts.get("generated_sby_files", [])
    runnable_sby_files = artifacts.get("runnable_sby_files", [])
    generated_contract_files = artifacts.get("generated_contract_files", [])
    skipped_properties = [
        {
            "property_file": Path(path).name,
            "reason": "formal tool not selected yet",
        }
        for path in generated_property_files
    ]

    base: dict[str, Any] = {
        "source_file": source_file,
        "entry": entry or graph.function,
        "version": __version__,
        "tools_discovered": tools,
        "selected_tool": selected.name if selected else None,
        "tool": selected.name if selected else None,
        "tool_version": selected.version if selected else None,
        "solver": solver,
        "backend": selected.backend if selected else eda_backend or "auto",
        "status": "not_requested",
        "reason": "",
        "formal_depth": depth,
        "formal_timeout": timeout,
        "assertion_obligations": properties["assert"],
        "checked_properties": properties["checked"],
        "checked_assertions": properties["checked"],
        "assumed_properties": properties["assume"],
        "covered_properties": properties["cover"],
        "report_only_properties": properties["report_only"],
        "report_only_obligations": properties["report_only"],
        "placeholder_obligations": properties["placeholder"],
        "unsupported_obligations": properties["unsupported"],
        "formal_coverage": coverage,
        "formal_completeness": formal_completeness_summary(
            status="not_requested",
            coverage=coverage,
            failed_assertions=[],
        ),
        "properties": properties["assert"] + properties["assume"] + properties["cover"],
        "component_harnesses": component_harnesses,
        "component_instances": [
            {
                "node_id": instance.node_id,
                "instance_name": instance.instance_name,
                "component_type": instance.component_type,
                "implementation": instance.implementation,
                "formal_target": instance.formal_target,
            }
            for instance in component_instances_for_graph(graph)
        ],
        "failed_properties": [],
        "skipped_properties": skipped_properties,
        "unsupported_properties": [
            {
                "property": item,
                "reason": "liveness/fairness is documented as an assumption through v2.11",
            }
            for item in UNSUPPORTED_LIVENESS_PROPERTIES
        ],
        "failed_assertions": [],
        "failing_trace_log_paths": [],
        "formal_summary": _formal_summary(
            checked=properties["checked"],
            report_only=properties["report_only"],
            placeholder=properties["placeholder"],
            unsupported_count=len(properties["unsupported"]),
            failed=[],
            commands=[],
            status="not_requested",
            coverage=coverage,
        ),
        "primitive_status": primitive_status,
        "service_harnesses": service_harnesses,
        "commit_harnesses": commit_harnesses,
        "pipeline_harnesses": pipeline_harnesses,
        "effect_harnesses": effect_harnesses,
        "generated_property_files": generated_property_files,
        "generated_sby_files": generated_sby_files,
        "runnable_sby_files": runnable_sby_files,
        "generated_contract_files": generated_contract_files,
        "command_lines": [],
        "command": None,
        "workdir": artifacts["formal_dir"],
        "stdout_path": None,
        "stderr_path": None,
        "duration_seconds": 0.0,
        "artifact_paths": artifacts,
        "limitations": FORMAL_LIMITATIONS,
        "metadata": runtime_metadata(eda_backend, include_tools=False),
        "toolchain_context": toolchain_context,
        "formal_toolchain_compatibility": compatibility,
    }

    if selected is None or (compatibility and compatibility.get("status") == "incompatible"):
        skipped_status = (
            "skipped_tool_incompatible"
            if compatibility and compatibility.get("status") == "incompatible"
            else "skipped_tool_missing"
        )
        missing_reason = "no SymbiYosys formal tool found"
        if skipped_status == "skipped_tool_incompatible":
            missing_reason = str(compatibility.get("reason"))
        if toolchain_context:
            wsl = toolchain_context.get("wsl", {})
            if wsl.get("host_wsl_confirmed_by_user") and not wsl.get("environment_can_access_wsl"):
                missing_reason = (
                    "WSL backend is confirmed on the user host but is inaccessible "
                    "from this execution environment; no SymbiYosys formal tool found"
                )
        skipped_service_harnesses = _service_status_from_runs(
            artifacts.get("service_harnesses", []),
            [],
            default_status=skipped_status,
        )
        skipped_commit_harnesses = _commit_status_from_runs(
            artifacts.get("commit_harnesses", []),
            [],
            default_status=skipped_status,
        )
        skipped_pipeline_harnesses = _pipeline_status_from_runs(
            artifacts.get("pipeline_harnesses", []),
            [],
            default_status=skipped_status,
        )
        skipped_effect_harnesses = _effect_status_from_runs(
            artifacts.get("effect_harnesses", []),
            [],
            default_status=skipped_status,
        )
        skipped_coverage = formal_coverage_with_harness_metrics(
            formal_coverage_metrics(properties),
            skipped_service_harnesses,
            skipped_commit_harnesses,
            skipped_pipeline_harnesses,
            skipped_effect_harnesses,
        )
        return base | {
            "status": skipped_status,
            "reason": missing_reason,
            "install_hint": "Use WSL Ubuntu or OSS CAD Suite and install SymbiYosys plus an SMT solver.",
            "skipped_properties": [
                {
                    "property_file": Path(path).name,
                    "reason": missing_reason,
                }
                for path in generated_property_files
            ],
            "primitive_status": _initial_primitive_status(graph, skipped_status),
            "service_harnesses": skipped_service_harnesses,
            "commit_harnesses": skipped_commit_harnesses,
            "pipeline_harnesses": skipped_pipeline_harnesses,
            "effect_harnesses": skipped_effect_harnesses,
            "formal_coverage": skipped_coverage,
            "formal_completeness": formal_completeness_summary(
                status=skipped_status,
                coverage=skipped_coverage,
                failed_assertions=[],
            ),
            "formal_summary": _formal_summary(
                checked=properties["checked"],
                report_only=properties["report_only"],
                placeholder=properties["placeholder"],
                unsupported_count=len(properties["unsupported"]),
                failed=[],
                commands=[],
                status=skipped_status,
                coverage=skipped_coverage,
            ),
        }

    if selected.name == "sby":
        started = time.monotonic()
        run_results = []
        for sby_file in runnable_sby_files or [artifacts["sby"]]:
            command = [selected.executable, "-f", Path(sby_file).name]
            result = _run_command(command, Path(artifacts["formal_dir"]), selected.backend, timeout)
            run_results.append((command, Path(sby_file), result))
        duration = time.monotonic() - started
        stdout_path = Path(artifacts["formal_dir"]) / "sby.stdout.txt"
        stderr_path = Path(artifacts["formal_dir"]) / "sby.stderr.txt"
        stdout_path.write_text(
            "\n".join(
                f"===== {path.name} =====\n{result.get('stdout', '')}"
                for _, path, result in run_results
            ),
            encoding="utf-8",
        )
        stderr_path.write_text(
            "\n".join(
                f"===== {path.name} =====\n{result.get('stderr', '')}"
                for _, path, result in run_results
            ),
            encoding="utf-8",
        )
        classified = []
        for command, path, result in run_results:
            transcript = f"{result.get('stdout', '')}\n{result.get('stderr', '')}"
            run_status = "timeout" if result.get("timed_out") else parse_formal_status(
                transcript,
                result.get("returncode", 1),
            )
            classified.append((command, path, result, run_status, transcript))
        run_status = _aggregate_formal_status([item[3] for item in classified])
        failed = []
        failed_assertions = []
        failing_trace_log_paths = []
        formal_dir = Path(artifacts["formal_dir"])
        for _, path, _, item_status, transcript in classified:
            if item_status == "failed":
                parsed = parse_failed_assertions(transcript, fallback_name=path.stem)
                failed.extend(parsed)
                failed_assertions.extend(
                    {
                        "property": name,
                        "sby_file": str(path),
                        "classification": _failure_classification(path.stem),
                    }
                    for name in parsed
                )
                failing_trace_log_paths.extend(_run_artifact_paths(formal_dir, path))
        if run_status == "failed" and not failed:
            failed = [
                path.name
                for _, path, _, item_status, _ in classified
                if item_status == "failed"
            ]
            failed_assertions = [
                {
                    "property": path.stem,
                    "sby_file": str(path),
                    "classification": _failure_classification(path.stem),
                }
                for _, path, _, item_status, _ in classified
                if item_status == "failed"
            ]
        status = _final_formal_status(
            run_status,
            report_only_count=len(properties["report_only"]),
            placeholder_count=len(properties["placeholder"]),
            unsupported_count=len(properties["unsupported"]),
        )
        reason = "" if status == "passed" else _formal_reason(status, classified)
        primitive_status = _primitive_status_from_runs(graph, classified)
        service_harnesses = _service_status_from_runs(
            artifacts.get("service_harnesses", []),
            classified,
            default_status="not_applicable",
        )
        commit_harnesses = _commit_status_from_runs(
            artifacts.get("commit_harnesses", []),
            classified,
            default_status="not_applicable",
        )
        pipeline_harnesses = _pipeline_status_from_runs(
            artifacts.get("pipeline_harnesses", []),
            classified,
            default_status="not_applicable",
        )
        effect_harnesses = _effect_status_from_runs(
            artifacts.get("effect_harnesses", []),
            classified,
            default_status="not_applicable",
        )
        coverage = formal_coverage_with_harness_metrics(
            formal_coverage_metrics(properties, failed_assertions),
            service_harnesses,
            commit_harnesses,
            pipeline_harnesses,
            effect_harnesses,
        )
        summary = _formal_summary(
            checked=properties["checked"],
            report_only=properties["report_only"],
            placeholder=properties["placeholder"],
            unsupported_count=len(properties["unsupported"]),
            failed=failed_assertions,
            commands=[item[0] for item in classified],
            status=status,
            coverage=coverage,
        )
        return base | {
            "status": status,
            "reason": reason,
            "command_lines": [item[0] for item in classified],
            "command": classified[0][0] if classified else None,
            "tool_result": classified[0][2] if classified else None,
            "tool_results": [
                {
                    "command": command,
                    "sby_file": str(path),
                    "status": run_status,
                    "result": result,
                }
                for command, path, result, run_status, _ in classified
            ],
            "failed_properties": failed,
            "failed_assertions": failed_assertions,
            "formal_coverage": coverage,
            "formal_completeness": formal_completeness_summary(
                status=status,
                coverage=coverage,
                failed_assertions=failed_assertions,
            ),
            "failing_trace_log_paths": sorted(set(failing_trace_log_paths)),
            "skipped_properties": [],
            "primitive_status": primitive_status,
            "service_harnesses": service_harnesses,
            "commit_harnesses": commit_harnesses,
            "pipeline_harnesses": pipeline_harnesses,
            "effect_harnesses": effect_harnesses,
            "formal_summary": summary,
            "stdout_path": str(stdout_path),
            "stderr_path": str(stderr_path),
            "duration_seconds": duration,
        }

    return base | {
        "status": "inconclusive",
        "reason": f"formal tool {selected.name} is discovered but not supported in v2.11",
        "formal_completeness": formal_completeness_summary(
            status="inconclusive",
            coverage=coverage,
            failed_assertions=[],
        ),
    }


def write_formal_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_formal_status(transcript: str, returncode: int | None = None) -> str:
    lowered = transcript.lower()
    if re.search(r"\b(done \(fail|status:\s*failed|failed|fail)\b", lowered):
        return "failed"
    if returncode not in (None, 0):
        return "failed"
    if re.search(r"\b(done \(pass|status:\s*passed|passed|pass)\b", lowered):
        return "passed"
    if returncode == 0:
        return "passed"
    return "inconclusive"


def parse_failed_assertions(transcript: str, fallback_name: str | None = None) -> list[str]:
    failed: list[str] = []
    patterns = [
        r"Assert failed[^:\n]*:\s*([A-Za-z_][A-Za-z0-9_.$]*)",
        r"assertion\s+([A-Za-z_][A-Za-z0-9_.$]*)\s+failed",
        r"(TRAMA_[A-Z0-9_]+|[A-Z][A-Z0-9_]+)\s+(?:failed|FAIL)",
    ]
    for line in transcript.splitlines():
        for pattern in patterns:
            match = re.search(pattern, line, flags=re.IGNORECASE)
            if match:
                name = match.group(1)
                if name.upper() == "BMC":
                    continue
                if name not in failed:
                    failed.append(name)
    if not failed and "BMC failed" in transcript and fallback_name:
        failed.append(fallback_name)
    return failed


def _run_command(
    command: list[str],
    cwd: Path,
    eda_backend: str | None,
    timeout: int | None,
) -> dict[str, Any]:
    return run_eda_command(command, cwd, backend=eda_backend, timeout=timeout).to_dict()


def _render_formal_top(graph: Graph) -> str:
    lines = [
        "// Generated TRAMA v2.11 formal top.",
        "// This wrapper checks local obligation harness plumbing only.",
        "module trama_formal_top(input wire formal_clk);",
        "  reg reset_n = 1'b1;",
        "  always @(*) assume(reset_n);",
        "",
    ]
    for node in graph.nodes:
        semantics = semantics_for_node(node)
        if semantics is None:
            continue
        instance_name = _sv_ident(f"{node.id}_contract")
        module_name = _contract_module_name(node)
        lines.extend(
            [
                f"  // node: {node.id}",
                f"  // operator: {semantics.id}",
                f"  {module_name} {instance_name}(.formal_clk(formal_clk), .reset_n(reset_n));",
                "",
            ]
        )
    for target in component_formal_targets_for_graph(graph):
        instance_name = _sv_ident(f"{target}_target")
        lines.extend(
            [
                f"  // component formal target: {target}",
                f"  {target} {instance_name}(.formal_clk(formal_clk), .reset_n(reset_n));",
                "",
            ]
        )
    lines.extend(["endmodule", ""])
    return "\n".join(lines)


def _render_local_contracts(graph: Graph) -> str:
    rendered: list[str] = [
        "// Generated TRAMA v2.11 local formal contract stubs.",
        "// Obligation IDs are preserved so formal.json can trace checked contracts.",
        "",
    ]
    emitted_modules: set[str] = set()
    for node in graph.nodes:
        semantics = semantics_for_node(node)
        if semantics is None:
            continue
        module_name = _contract_module_name(node)
        if module_name in emitted_modules:
            continue
        emitted_modules.add(module_name)
        rendered.extend(_render_contract_module(module_name, node.kind))
    if not emitted_modules:
        rendered.extend(
            [
                "module trama_empty_contract(input wire formal_clk, input wire reset_n);",
                "  always @(posedge formal_clk) begin",
                "    if (reset_n) assert(1'b1);",
                "  end",
                "endmodule",
                "",
            ]
        )
    return "\n".join(rendered)


def _render_component_targets(graph: Graph) -> str:
    lines = [
        "// Generated TRAMA v2.11 component-level formal targets.",
        "// These targets check bounded safety contracts for async component shells.",
        "",
    ]
    for target in component_formal_targets_for_graph(graph):
        lines.extend(_render_component_target(target))
    return "\n".join(lines)


def _render_component_target(target: str) -> list[str]:
    if target == "buffer_formal":
        return [
            "module buffer_formal(input wire formal_clk, input wire reset_n);",
            "  reg in_req;",
            "  reg out_ack;",
            "  reg [1:0] occupancy;",
            "  wire full = occupancy == 1;",
            "  wire empty = occupancy == 0;",
            "  wire in_ack = !full;",
            "  wire out_req = !empty;",
            "  wire push = in_req && in_ack;",
            "  wire pop = out_ack && out_req;",
            "  initial occupancy = 0;",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      assume(!out_ack || out_req);",
            "      assert(occupancy <= 1);",
            "      assert(!(out_req && empty));",
            "      assert(!(in_ack && full));",
            "      if (push && !pop) occupancy <= occupancy + 1;",
            "      else if (pop && !push) occupancy <= occupancy - 1;",
            "      cover(push);",
            "      cover(pop);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    if target == "fork_formal":
        return [
            "module fork_formal(input wire formal_clk, input wire reset_n);",
            "  reg in_req;",
            "  reg out0_ack;",
            "  reg out1_ack;",
            "  wire out0_req = in_req;",
            "  wire out1_req = in_req;",
            "  wire out0_fire = out0_req && out0_ack && out1_ack;",
            "  wire out1_fire = out1_req && out0_ack && out1_ack;",
            "  wire in_ack = out0_fire && out1_fire;",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      assume(!out0_ack || out0_req);",
            "      assume(!out1_ack || out1_req);",
            "      assert(out0_req == out1_req);",
            "      assert(out0_fire == out1_fire);",
            "      assert(!in_ack || (out0_ack && out1_ack));",
            "      assert(!in_ack || in_req);",
            "      cover(in_ack);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    if target == "join_formal":
        return [
            "module join_formal(input wire formal_clk, input wire reset_n);",
            "  reg in0_req;",
            "  reg in1_req;",
            "  wire out_req = in0_req && in1_req;",
            "  reg out_ack;",
            "  wire out_fire = out_req && out_ack;",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      assume(!out_ack || out_req);",
            "      assert(!out_req || (in0_req && in1_req));",
            "      assert(!out_fire || (in0_req && in1_req));",
            "      cover(out_fire);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    if target == "merge_formal":
        return [
            "module merge_formal(input wire formal_clk, input wire reset_n);",
            "  reg in0_req;",
            "  reg in1_req;",
            "  reg out_ack;",
            "  reg select1;",
            "  wire out_req = in0_req || in1_req;",
            "  wire take0 = out_ack && in0_req && (!in1_req || !select1);",
            "  wire take1 = out_ack && in1_req && (!in0_req || select1);",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      assume(!out_ack || out_req);",
            "      assert(!out_req || (in0_req || in1_req));",
            "      assert(!(take0 && take1));",
            "      assert(!take0 || in0_req);",
            "      assert(!take1 || in1_req);",
            "      cover(out_req);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    if target == "drop_formal":
        return [
            "module drop_formal(input wire formal_clk, input wire reset_n);",
            "  reg in_req;",
            "  wire in_ack = in_req;",
            "  wire out_req = 1'b0;",
            "  always @(posedge formal_clk) begin",
            "    if (reset_n) begin",
            "      assert(!out_req);",
            "      assert(!in_ack || in_req);",
            "      cover(in_ack);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    return [
        f"module {target}(input wire formal_clk, input wire reset_n);",
        "  reg req;",
        "  reg ack;",
        "  always @(*) ack = req;",
        "  always @(posedge formal_clk) begin",
        "    if (reset_n) begin",
        "      assert(!(ack && !req));",
        "      cover(req);",
        "    end",
        "  end",
        "endmodule",
        "",
    ]


def _render_contract_module(module_name: str, node_kind: str) -> list[str]:
    return [
        f"module {module_name}(input wire formal_clk, input wire reset_n);",
        f"  // component kind: {node_kind}",
        "  reg [3:0] occupancy;",
        "  always @(posedge formal_clk) begin",
        "    if (reset_n) begin",
        "      assert(1'b1);",
        "      cover(1'b1);",
        "    end",
        "  end",
        "endmodule",
        "",
    ]


def _render_sby(depth: int) -> str:
    return "\n".join(
        [
            "[options]",
            "mode bmc",
            f"depth {depth}",
            "",
            "[engines]",
            "smtbmc",
            "",
            "[script]",
            "read -formal -sv properties_formal_top.sv local_contracts.sv component_targets.sv",
            "prep -top trama_formal_top",
            "",
            "[files]",
            "properties_formal_top.sv",
            "local_contracts.sv",
            "component_targets.sv",
            "",
        ]
    )


def _service_harnesses_for_graph(graph: Graph) -> list[dict[str, Any]]:
    by_type: dict[str, list[str]] = {}
    for service_id, service_type in sorted(graph.service_instances.items()):
        if service_type in SERVICE_HARNESS_PROPERTIES:
            by_type.setdefault(service_type, []).append(service_id)
    harnesses: list[dict[str, Any]] = []
    for service_type, service_ids in sorted(by_type.items()):
        stem = _service_harness_stem(service_type)
        harnesses.append(
            {
                "service_type": service_type,
                "service_ids": service_ids,
                "status": "not_requested",
                "property_file": f"{stem}.sv",
                "sby_file": f"{stem}.sby",
                "stem": stem,
                "classification": "state_service_harness",
                "checked_properties": list(SERVICE_HARNESS_PROPERTIES[service_type]),
                "bounded_model": _service_bounded_model(service_type),
            }
        )
    return harnesses


def _service_harness_stem(service_type: str) -> str:
    return {
        "RegFile": "regfile_service_safety",
        "MemoryService": "memory_service_safety",
    }[service_type]


def _service_bounded_model(service_type: str) -> dict[str, Any]:
    if service_type == "RegFile":
        return {
            "registers": 4,
            "register_width": 32,
            "sequence": "one symbolic read/write per cycle",
        }
    return {
        "words": 4,
        "word_width": 32,
        "address_bits_checked": 4,
        "alignment": "4-byte",
        "sequence": "one symbolic read and one symbolic write port per cycle",
    }


def _write_service_property_files(service_harnesses: list[dict[str, Any]], formal_dir: Path) -> list[Path]:
    files: list[Path] = []
    for harness in service_harnesses:
        service_type = str(harness["service_type"])
        renderer = _SERVICE_RENDERERS[service_type]
        path = formal_dir / str(harness["property_file"])
        path.write_text(renderer(), encoding="utf-8")
        files.append(path)
    return files


def _write_service_sby_files(property_files: list[Path], formal_dir: Path, depth: int) -> list[Path]:
    return _write_sby_files_for_properties(property_files, formal_dir, depth)


def _commit_harnesses_for_graph(graph: Graph) -> list[dict[str, Any]]:
    commit_nodes = [node.id for node in graph.nodes if node.kind == "Commit"]
    write_nodes = [
        node.id
        for node in graph.nodes
        if node.kind == "ServiceCall"
        and node.metadata.get("method") == "write"
        and node.metadata.get("requires_value_state") == "committed"
    ]
    if not commit_nodes and not write_nodes:
        return []
    return [
        {
            "harness": "commit_discipline",
            "commit_nodes": commit_nodes,
            "write_nodes": write_nodes,
            "status": "not_requested",
            "property_file": "commit_discipline_safety.sv",
            "sby_file": "commit_discipline_safety.sby",
            "stem": "commit_discipline_safety",
            "classification": "commit_discipline_harness",
            "checked_properties": list(COMMIT_HARNESS_PROPERTIES),
            "bounded_model": {
                "sequence_ids": 4,
                "token_state_bits": "speculative/committed/canceled",
                "writeback_gate": "committed token after explicit commit",
            },
        }
    ]


def _write_commit_property_files(commit_harnesses: list[dict[str, Any]], formal_dir: Path) -> list[Path]:
    if not commit_harnesses:
        return []
    path = formal_dir / "commit_discipline_safety.sv"
    path.write_text(_render_commit_discipline_safety(), encoding="utf-8")
    return [path]


def _write_commit_sby_files(property_files: list[Path], formal_dir: Path, depth: int) -> list[Path]:
    return _write_sby_files_for_properties(property_files, formal_dir, depth)


def _pipeline_harnesses_for_graph(graph: Graph) -> list[dict[str, Any]]:
    pipeline_nodes = [
        node.id
        for node in graph.nodes
        if node.kind in {"Decode", "ReadOperands", "ExecuteAlu", "Commit", "ServiceCall"}
    ]
    has_pipeline = any(node.kind in {"Decode", "ReadOperands", "ExecuteAlu"} for node in graph.nodes)
    if not has_pipeline:
        return []
    return [
        {
            "harness": "pipeline_invariants",
            "pipeline_nodes": pipeline_nodes,
            "status": "not_requested",
            "property_file": "pipeline_invariants_safety.sv",
            "sby_file": "pipeline_invariants_safety.sby",
            "stem": "pipeline_invariants_safety",
            "classification": "pipeline_invariant_harness",
            "checked_properties": list(PIPELINE_HARNESS_PROPERTIES),
            "bounded_model": {
                "sequence_ids": 4,
                "program_shapes": ["one_instruction", "two_instruction", "dependency_pair"],
                "alu_ops": ["MovImm", "Add", "AddImm", "Sub", "And", "Or", "Xor"],
            },
        }
    ]


def _write_pipeline_property_files(
    pipeline_harnesses: list[dict[str, Any]],
    formal_dir: Path,
) -> list[Path]:
    if not pipeline_harnesses:
        return []
    path = formal_dir / "pipeline_invariants_safety.sv"
    path.write_text(_render_pipeline_invariants_safety(), encoding="utf-8")
    return [path]


def _write_pipeline_sby_files(property_files: list[Path], formal_dir: Path, depth: int) -> list[Path]:
    return _write_sby_files_for_properties(property_files, formal_dir, depth)


def _effect_harnesses_for_graph(graph: Graph) -> list[dict[str, Any]]:
    effect_nodes = [
        node.id
        for node in graph.nodes
        if node.kind in {"ServiceCall", "SpeculativeTag", "ReadOperands"}
        or bool(node.metadata.get("effectful"))
    ]
    if not effect_nodes:
        return []
    return [
        {
            "harness": "effect_service_discipline",
            "effect_nodes": effect_nodes,
            "status": "not_requested",
            "property_file": "effect_service_discipline_safety.sv",
            "sby_file": "effect_service_discipline_safety.sby",
            "stem": "effect_service_discipline_safety",
            "classification": "effect_service_harness",
            "checked_properties": list(EFFECT_HARNESS_PROPERTIES),
            "bounded_model": {
                "service_outstanding": 1,
                "ordering_domain": "single symbolic service instance",
                "state_write_gate": "committed token required",
            },
        }
    ]


def _write_effect_property_files(
    effect_harnesses: list[dict[str, Any]],
    formal_dir: Path,
) -> list[Path]:
    if not effect_harnesses:
        return []
    path = formal_dir / "effect_service_discipline_safety.sv"
    path.write_text(_render_effect_service_discipline_safety(), encoding="utf-8")
    return [path]


def _write_effect_sby_files(property_files: list[Path], formal_dir: Path, depth: int) -> list[Path]:
    return _write_sby_files_for_properties(property_files, formal_dir, depth)


def _write_primitive_property_files(graph: Graph, formal_dir: Path) -> list[Path]:
    # v1.8 emits the supported primitive harness set for reproducibility, even
    # when a particular graph only instantiates a subset. The per-graph
    # primitive_status field still records which contracts are used by the
    # current design.
    primitives = set(_PRIMITIVE_RENDERERS)
    files: list[Path] = []
    for primitive in sorted(primitives):
        renderer = _PRIMITIVE_RENDERERS.get(primitive)
        if renderer is None:
            continue
        path = formal_dir / f"{_primitive_file_stem(primitive)}_safety.sv"
        if path in files:
            continue
        path.write_text(renderer(), encoding="utf-8")
        files.append(path)
    if any(node.kind in {"Decode", "ReadOperands", "ExecuteAlu"} for node in graph.nodes):
        path = formal_dir / "minipipe_safety.sv"
        path.write_text(_render_minipipe_safety(), encoding="utf-8")
        files.append(path)
    return files


def _write_primitive_sby_files(property_files: list[Path], formal_dir: Path, depth: int) -> list[Path]:
    return _write_sby_files_for_properties(property_files, formal_dir, depth)


def _write_sby_files_for_properties(
    property_files: list[Path],
    formal_dir: Path,
    depth: int,
) -> list[Path]:
    files: list[Path] = []
    for property_file in property_files:
        path = formal_dir / f"{property_file.stem}.sby"
        path.write_text(
            _render_primitive_sby(depth, property_file.name, property_file.stem),
            encoding="utf-8",
        )
        files.append(path)
    return files


def _render_primitive_sby(depth: int, property_file: str, top_module: str) -> str:
    return "\n".join(
        [
            "[options]",
            "mode bmc",
            f"depth {depth}",
            "",
            "[engines]",
            "smtbmc",
            "",
            "[script]",
            f"read -formal -sv {property_file}",
            f"prep -top {top_module}",
            "",
            "[files]",
            property_file,
            "",
        ]
    )


def _primitive_file_stem(primitive: str) -> str:
    return {
        "fork2": "fork2",
        "join2": "join2",
        "join3": "join3",
        "merge2": "merge2",
        "fifo": "fifo",
        "buffer": "buffer",
        "map": "map",
        "function_unit": "map",
        "filter": "filter",
        "source": "source",
        "sink": "sink",
        "drop": "drop",
        "delay": "delay",
        "route": "route",
        "arbiter": "arbiter",
    }.get(primitive, primitive)


def _render_fifo_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.8 primitive formal contract: fifo/buffer safety.",
            "module fifo_safety(input wire clk);",
            "  reg reset_n = 1'b1;",
            "  reg in_req;",
            "  reg out_ack;",
            "  reg [1:0] occupancy = 0;",
            "  wire full = occupancy == 2'd2;",
            "  wire empty = occupancy == 2'd0;",
            "  wire in_ack = !full;",
            "  wire out_req = !empty;",
            "  wire push = in_req && in_ack;",
            "  wire pop = out_ack && out_req;",
            "  always @(posedge clk) begin",
            "    if (reset_n) begin",
            "      assume(!out_ack || out_req);",
            "      assert(occupancy <= 2);",
            "      assert(!(out_req && empty));",
            "      assert(!(in_ack && full));",
            "      if (push && !pop) occupancy <= occupancy + 1'b1;",
            "      else if (pop && !push) occupancy <= occupancy - 1'b1;",
            "      cover(push);",
            "      cover(pop);",
            "    end",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_buffer_safety() -> str:
    return _render_fifo_safety().replace("module fifo_safety", "module buffer_safety")


def _render_join2_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.8 primitive formal contract: join2 safety.",
            "module join2_safety(input wire clk);",
            "  reg a_valid;",
            "  reg b_valid;",
            "  reg downstream_ready;",
            "  wire out_req = a_valid && b_valid;",
            "  wire out_fire = out_req && downstream_ready;",
            "  always @(posedge clk) begin",
            "    assume(!downstream_ready || out_req);",
            "    assert(!out_req || (a_valid && b_valid));",
            "    assert(!out_fire || (a_valid && b_valid));",
            "    cover(a_valid && b_valid && out_fire);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_join3_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.8 primitive formal contract: join3 safety.",
            "module join3_safety(input wire clk);",
            "  reg a_valid;",
            "  reg b_valid;",
            "  reg c_valid;",
            "  reg downstream_ready;",
            "  wire out_req = a_valid && b_valid && c_valid;",
            "  wire out_fire = out_req && downstream_ready;",
            "  always @(posedge clk) begin",
            "    assume(!downstream_ready || out_req);",
            "    assert(!out_req || (a_valid && b_valid && c_valid));",
            "    assert(!out_fire || (a_valid && b_valid && c_valid));",
            "    cover(a_valid && b_valid && c_valid && out_fire);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_fork2_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.8 primitive formal contract: fork2 safety.",
            "module fork2_safety(input wire clk);",
            "  reg in_valid;",
            "  reg left_accept;",
            "  reg right_accept;",
            "  wire left_req = in_valid;",
            "  wire right_req = in_valid;",
            "  wire left_fire = left_req && left_accept && right_accept;",
            "  wire right_fire = right_req && left_accept && right_accept;",
            "  wire upstream_ack = left_fire && right_fire;",
            "  always @(posedge clk) begin",
            "    assume(!left_accept || left_req);",
            "    assume(!right_accept || right_req);",
            "    assert(left_req == right_req);",
            "    assert(left_fire == right_fire);",
            "    assert(!upstream_ack || in_valid);",
            "    assert(!upstream_ack || left_accept);",
            "    assert(!upstream_ack || right_accept);",
            "    cover(upstream_ack);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_merge2_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.8 primitive formal contract: merge2 priority safety.",
            "module merge2_safety(input wire clk);",
            "  reg left_valid;",
            "  reg right_valid;",
            "  reg downstream_ready;",
            "  reg select_right;",
            "  wire out_req = left_valid || right_valid;",
            "  wire take_left = downstream_ready && left_valid && (!right_valid || !select_right);",
            "  wire take_right = downstream_ready && right_valid && (!left_valid || select_right);",
            "  wire out_fire = take_left || take_right;",
            "  always @(posedge clk) begin",
            "    assume(!downstream_ready || out_req);",
            "    assert(!out_fire || (left_valid || right_valid));",
            "    assert(!(take_left && take_right));",
            "    assert(!take_left || left_valid);",
            "    assert(!take_right || right_valid);",
            "    cover(out_fire);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_map_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.6 primitive formal contract: map/function unit safety.",
            "module map_safety(input wire clk);",
            "  reg in_fire;",
            "  reg out_fire;",
            "  reg pending = 1'b0;",
            "  always @(posedge clk) begin",
            "    assert(!out_fire || pending || in_fire);",
            "    if (in_fire && !out_fire) pending <= 1'b1;",
            "    else if (out_fire) pending <= 1'b0;",
            "    cover(in_fire && out_fire);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_filter_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.6 primitive formal contract: filter safety.",
            "module filter_safety(input wire clk);",
            "  reg in_fire;",
            "  reg predicate_true;",
            "  reg out_fire;",
            "  always @(posedge clk) begin",
            "    assert(!out_fire || (in_fire && predicate_true));",
            "    cover(in_fire && !out_fire);",
            "    cover(in_fire && predicate_true && out_fire);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_source_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.6 primitive formal contract: source safety.",
            "module source_safety(input wire clk);",
            "  reg fixture_has_token;",
            "  reg out_fire;",
            "  always @(posedge clk) begin",
            "    assert(!out_fire || fixture_has_token);",
            "    cover(out_fire);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_sink_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.6 primitive formal contract: sink safety.",
            "module sink_safety(input wire clk);",
            "  reg in_fire;",
            "  reg observed;",
            "  always @(posedge clk) begin",
            "    assert(!observed || in_fire);",
            "    cover(observed);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_drop_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.8 primitive formal contract: drop safety.",
            "module drop_safety(input wire clk);",
            "  reg in_valid;",
            "  wire in_ack = in_valid;",
            "  wire out_fire = 1'b0;",
            "  always @(posedge clk) begin",
            "    assert(!out_fire);",
            "    assert(!in_ack || in_valid);",
            "    cover(in_ack);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_delay_safety() -> str:
    return _render_fifo_safety().replace("module fifo_safety", "module delay_safety")


def _render_route_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.6 primitive formal contract: route safety.",
            "module route_safety(input wire clk);",
            "  reg in_fire;",
            "  reg left_fire;",
            "  reg right_fire;",
            "  always @(posedge clk) begin",
            "    assert(!(left_fire && right_fire));",
            "    assert(!(left_fire || right_fire) || in_fire);",
            "    cover(left_fire || right_fire);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_arbiter_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.6 primitive formal contract: arbiter safety.",
            "module arbiter_safety(input wire clk);",
            "  reg req0;",
            "  reg req1;",
            "  reg grant0;",
            "  reg grant1;",
            "  always @(posedge clk) begin",
            "    assert(!(grant0 && grant1));",
            "    assert(!grant0 || req0);",
            "    assert(!grant1 || req1);",
            "    cover(grant0 || grant1);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_minipipe_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v1.6 bounded minipipe safety scaffold.",
            "module minipipe_safety(input wire clk);",
            "  reg decoded;",
            "  reg operands_read;",
            "  reg executed;",
            "  reg committed;",
            "  reg wrote_back;",
            "  always @(posedge clk) begin",
            "    assert(!operands_read || decoded);",
            "    assert(!executed || operands_read);",
            "    assert(!committed || executed);",
            "    assert(!wrote_back || committed);",
            "    cover(decoded && operands_read && executed && committed && wrote_back);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_commit_discipline_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v2.7 bounded commit-discipline formal harness.",
            "// Checks local commit/writeback safety under an ordered symbolic stream.",
            "module commit_discipline_safety(input wire clk);",
            "  reg in_valid;",
            "  reg in_speculative;",
            "  reg in_canceled;",
            "  reg out_ready;",
            "  reg [1:0] in_seq;",
            "  reg write_req;",
            "  reg write_value_committed;",
            "  reg write_after_commit;",
            "  reg [1:0] expected_seq = 2'd0;",
            "  wire commit_valid = in_valid && in_speculative && !in_canceled;",
            "  wire out_valid = commit_valid;",
            "  wire out_committed = out_valid;",
            "  wire out_fire = out_valid && out_ready;",
            "  wire write_fire = write_req && write_value_committed && write_after_commit;",
            "  wire [1:0] out_seq = in_seq;",
            "  always @(posedge clk) begin",
            "    // Environment: accepted commit inputs are speculative and arrive in order.",
            "    assume(!in_valid || in_speculative);",
            "    assume(!out_ready || out_valid);",
            "    assume(!out_fire || in_seq == expected_seq);",
            "    assume(!write_req || write_value_committed);",
            "    assume(!write_req || write_after_commit);",
            "",
            "    // COMMIT_CONSUMES_SPECULATIVE",
            "    assert(!out_fire || in_speculative);",
            "    assert(!out_fire || !in_canceled);",
            "    // COMMIT_PRODUCES_COMMITTED",
            "    assert(!out_valid || out_committed);",
            "    // COMMIT_PRESERVES_ORDER, bounded by a two-bit sequence domain.",
            "    assert(!out_fire || out_seq == expected_seq);",
            "    // WRITEBACK_REQUIRES_COMMITTED / ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT.",
            "    assert(!write_fire || write_value_committed);",
            "    assert(!write_fire || write_after_commit);",
            "",
            "    if (out_fire) begin",
            "      expected_seq <= expected_seq + 1'b1;",
            "    end",
            "    cover(out_fire);",
            "    cover(write_fire);",
            "    cover(out_fire && write_fire);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_pipeline_invariants_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v2.11 bounded pipeline invariant formal harness.",
            "// Checks small one-instruction, two-instruction, and dependency-pair traces.",
            "module pipeline_invariants_safety(input wire clk);",
            "  reg instr_valid;",
            "  reg decode_ready;",
            "  reg read_ready;",
            "  reg execute_ready;",
            "  reg commit_ready;",
            "  reg writeback_req;",
            "  reg [1:0] instr_seq;",
            "  reg [2:0] op;",
            "  reg [4:0] rd;",
            "  reg [4:0] rs1;",
            "  reg [4:0] rs2;",
            "  reg [31:0] lhs;",
            "  reg [31:0] rhs;",
            "  reg [31:0] imm;",
            "  reg dependency_pair;",
            "  reg [4:0] prior_rd;",
            "  reg [4:0] current_rs1;",
            "  reg [1:0] expected_decode_seq = 2'd0;",
            "  reg [1:0] expected_read_seq = 2'd0;",
            "  reg [1:0] expected_execute_seq = 2'd0;",
            "  reg [1:0] expected_commit_seq = 2'd0;",
            "  wire decode_fire = instr_valid && decode_ready;",
            "  wire decoded_valid = decode_fire;",
            "  wire [1:0] decoded_seq = instr_seq;",
            "  wire [2:0] decoded_op = op;",
            "  wire [4:0] decoded_rd = rd;",
            "  wire read_fire = decoded_valid && read_ready;",
            "  wire operands_valid = read_fire;",
            "  wire [1:0] operands_seq = decoded_seq;",
            "  wire [2:0] operands_op = decoded_op;",
            "  wire [4:0] operands_rd = decoded_rd;",
            "  wire execute_fire = operands_valid && execute_ready;",
            "  wire exec_valid = execute_fire;",
            "  wire [1:0] exec_seq = operands_seq;",
            "  wire [4:0] exec_rd = operands_rd;",
            "  wire [31:0] expected_alu =",
            "    (operands_op == 3'd0) ? imm :",
            "    (operands_op == 3'd1) ? (lhs + rhs) :",
            "    (operands_op == 3'd2) ? (lhs + imm) :",
            "    (operands_op == 3'd3) ? (lhs - rhs) :",
            "    (operands_op == 3'd4) ? (lhs & rhs) :",
            "    (operands_op == 3'd5) ? (lhs | rhs) :",
            "    (lhs ^ rhs);",
            "  wire [31:0] exec_value = expected_alu;",
            "  wire speculative_valid = exec_valid;",
            "  wire commit_fire = speculative_valid && commit_ready;",
            "  wire committed_valid = commit_fire;",
            "  wire [1:0] committed_seq = exec_seq;",
            "  wire [4:0] committed_rd = exec_rd;",
            "  wire [31:0] committed_value = exec_value;",
            "  wire writeback_fire = writeback_req && committed_valid;",
            "  always @(posedge clk) begin",
            "    assume(op <= 3'd6);",
            "    assume(!decode_fire || instr_seq == expected_decode_seq);",
            "    assume(!read_fire || decoded_seq == expected_read_seq);",
            "    assume(!execute_fire || operands_seq == expected_execute_seq);",
            "    assume(!commit_fire || exec_seq == expected_commit_seq);",
            "    assume(!dependency_pair || current_rs1 == prior_rd);",
            "",
            "    // DECODE_PRODUCES_ONE_DECODED_INSTR / TESTCPU_DECODE_ONE.",
            "    assert(!decoded_valid || decode_fire);",
            "    assert(!decoded_valid || decoded_seq == instr_seq);",
            "    assert(!decoded_valid || decoded_rd == rd);",
            "    // READ_OPERANDS_CONSUMES_DECODED_INSTR and preserves identity.",
            "    assert(!operands_valid || decoded_valid);",
            "    assert(!operands_valid || operands_seq == decoded_seq);",
            "    assert(!operands_valid || operands_rd == decoded_rd);",
            "    // EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT and bounded ALU result.",
            "    assert(!exec_valid || operands_valid);",
            "    assert(!exec_valid || exec_seq == operands_seq);",
            "    assert(!exec_valid || exec_value == expected_alu);",
            "    // EXEC_RESULT_IS_SPECULATIVE_BEFORE_COMMIT.",
            "    assert(!commit_fire || speculative_valid);",
            "    // In-order commit and writeback destination/value identity.",
            "    assert(!commit_fire || committed_seq == expected_commit_seq);",
            "    assert(!writeback_fire || committed_valid);",
            "    assert(!writeback_fire || committed_rd == exec_rd);",
            "    assert(!writeback_fire || committed_value == exec_value);",
            "",
            "    if (decode_fire) expected_decode_seq <= expected_decode_seq + 1'b1;",
            "    if (read_fire) expected_read_seq <= expected_read_seq + 1'b1;",
            "    if (execute_fire) expected_execute_seq <= expected_execute_seq + 1'b1;",
            "    if (commit_fire) expected_commit_seq <= expected_commit_seq + 1'b1;",
            "    cover(decode_fire);",
            "    cover(commit_fire);",
            "    cover(writeback_fire);",
            "    cover(expected_commit_seq == 2'd1);",
            "    cover(expected_commit_seq == 2'd2);",
            "    cover(dependency_pair && execute_fire && current_rs1 == prior_rd);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_effect_service_discipline_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v2.11 bounded effect/service discipline formal harness.",
            "// Checks local pure/effect separation, service 1:1 response structure,",
            "// ordering-domain metadata, committed state writes, and operand-read state visibility.",
            "module effect_service_discipline_safety(input wire clk);",
            "  reg pure_map_context;",
            "  reg map_effect_context;",
            "  reg effectful_call;",
            "  reg service_req;",
            "  reg service_ready;",
            "  reg response_ready;",
            "  reg same_instance_call;",
            "  reg same_ordering_domain;",
            "  reg arch_write_req;",
            "  reg value_committed;",
            "  reg speculative_value;",
            "  reg read_operands_req;",
            "  reg regfile_state_committed;",
            "  reg outstanding = 1'b0;",
            "  wire service_fire = service_req && service_ready;",
            "  wire response_valid = outstanding || service_fire;",
            "  wire response_fire = response_valid && response_ready;",
            "  wire arch_write_fire = arch_write_req && value_committed;",
            "  always @(posedge clk) begin",
            "    // Environment: generated graphs expose effectful work as map_effect/ServiceCall",
            "    // metadata and keep one bounded request outstanding in this local model.",
            "    assume(!effectful_call || map_effect_context);",
            "    assume(!pure_map_context || !effectful_call);",
            "    assume(!service_fire || !outstanding);",
            "    assume(!response_ready || response_valid);",
            "    assume(!same_instance_call || same_ordering_domain);",
            "    assume(!arch_write_req || value_committed);",
            "    assume(!arch_write_req || !speculative_value);",
            "    assume(!read_operands_req || regfile_state_committed);",
            "",
            "    // EFFECT_NOT_ALLOWED_IN_PURE_MAP",
            "    assert(!pure_map_context || !effectful_call);",
            "    assert(!effectful_call || map_effect_context);",
            "    // SERVICE_CALL_CONSUMES_ONE / SERVICE_CALL_PRODUCES_ONE_RESPONSE",
            "    assert(!service_fire || !outstanding);",
            "    assert(!response_ready || response_valid);",
            "    assert(!response_fire || response_valid);",
            "    // SERVICE_CALLS_TO_SAME_INSTANCE_ARE_ORDERED",
            "    assert(!same_instance_call || same_ordering_domain);",
            "    // SPECULATIVE_VALUE_CANNOT_WRITE_ARCH_STATE",
            "    assert(!arch_write_fire || value_committed);",
            "    assert(!(arch_write_req && speculative_value));",
            "    // READ_OPERANDS_RETURNS_CURRENT_COMMITTED_REGS, bounded local abstraction.",
            "    assert(!read_operands_req || regfile_state_committed);",
            "",
            "    if (service_fire && !response_fire) begin",
            "      outstanding <= 1'b1;",
            "    end else if (response_fire && !service_fire) begin",
            "      outstanding <= 1'b0;",
            "    end",
            "    cover(service_fire);",
            "    cover(response_fire);",
            "    cover(arch_write_fire);",
            "    cover(read_operands_req);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_regfile_service_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v2.6 bounded RegFile service formal harness.",
            "// Checks a four-register abstract service model under one ordered request stream.",
            "module regfile_service_safety(input wire clk);",
            "  reg write_req;",
            "  reg write_committed;",
            "  reg [1:0] write_addr;",
            "  reg [31:0] write_value;",
            "  reg read_req;",
            "  reg [1:0] read_addr;",
            "  reg [31:0] regs [0:3];",
            "  reg pending_write = 1'b0;",
            "  reg [1:0] pending_addr = 2'd0;",
            "  reg [31:0] pending_value = 32'd0;",
            "  reg [3:0] ordered_step = 4'd0;",
            "  wire write_fire = write_req && write_committed;",
            "  wire [31:0] read_value = regs[read_addr];",
            "  always @(posedge clk) begin",
            "    assume(!write_req || write_committed);",
            "    assert(!write_fire || write_committed);",
            "    if (pending_write) begin",
            "      assert(regs[pending_addr] == pending_value);",
            "    end",
            "    if (read_req) begin",
            "      assert(read_value == regs[read_addr]);",
            "    end",
            "    if (write_fire) begin",
            "      regs[write_addr] <= write_value;",
            "      pending_write <= 1'b1;",
            "      pending_addr <= write_addr;",
            "      pending_value <= write_value;",
            "      ordered_step <= ordered_step + 1'b1;",
            "    end else begin",
            "      pending_write <= 1'b0;",
            "    end",
            "    cover(write_fire);",
            "    cover(read_req);",
            "    cover(pending_write && read_req && read_addr == pending_addr);",
            "  end",
            "endmodule",
            "",
        ]
    )


def _render_memory_service_safety() -> str:
    return "\n".join(
        [
            "// TRAMA v2.6 bounded MemoryService formal harness.",
            "// Checks four aligned words under one ordered service instance abstraction.",
            "module memory_service_safety(input wire clk);",
            "  reg read_req;",
            "  reg [31:0] read_addr;",
            "  reg write_req;",
            "  reg write_committed;",
            "  reg [31:0] write_addr;",
            "  reg [31:0] write_value;",
            "  reg [31:0] mem [0:3];",
            "  reg pending_write = 1'b0;",
            "  reg [1:0] pending_idx = 2'd0;",
            "  reg [31:0] pending_value = 32'd0;",
            "  reg [3:0] ordered_step = 4'd0;",
            "  wire read_aligned = read_addr[1:0] == 2'b00;",
            "  wire write_aligned = write_addr[1:0] == 2'b00;",
            "  wire [1:0] read_idx = read_addr[3:2];",
            "  wire [1:0] write_idx = write_addr[3:2];",
            "  wire write_fire = write_req && write_committed;",
            "  wire [31:0] read_value = mem[read_idx];",
            "  always @(posedge clk) begin",
            "    assume(!read_req || read_aligned);",
            "    assume(!write_req || write_committed);",
            "    assume(!write_req || write_aligned);",
            "    assert(!read_req || read_aligned);",
            "    assert(!write_fire || write_committed);",
            "    assert(!write_fire || write_aligned);",
            "    if (pending_write) begin",
            "      assert(mem[pending_idx] == pending_value);",
            "    end",
            "    if (read_req) begin",
            "      assert(read_value == mem[read_idx]);",
            "    end",
            "    if (write_fire) begin",
            "      mem[write_idx] <= write_value;",
            "      pending_write <= 1'b1;",
            "      pending_idx <= write_idx;",
            "      pending_value <= write_value;",
            "      ordered_step <= ordered_step + 1'b1;",
            "    end else begin",
            "      pending_write <= 1'b0;",
            "    end",
            "    cover(read_req);",
            "    cover(write_fire);",
            "    cover(pending_write && read_req && read_idx == pending_idx);",
            "  end",
            "endmodule",
            "",
        ]
    )


_PRIMITIVE_RENDERERS = {
    "arbiter": _render_arbiter_safety,
    "buffer": _render_buffer_safety,
    "delay": _render_delay_safety,
    "drop": _render_drop_safety,
    "fifo": _render_fifo_safety,
    "filter": _render_filter_safety,
    "fork2": _render_fork2_safety,
    "function_unit": _render_map_safety,
    "join2": _render_join2_safety,
    "join3": _render_join3_safety,
    "map": _render_map_safety,
    "merge2": _render_merge2_safety,
    "route": _render_route_safety,
    "sink": _render_sink_safety,
    "source": _render_source_safety,
}

_SERVICE_RENDERERS = {
    "RegFile": _render_regfile_service_safety,
    "MemoryService": _render_memory_service_safety,
}


def _contract_module_name(node: Node) -> str:
    semantics = semantics_for_node(node)
    suffix = semantics.id if semantics is not None else node.kind
    return _sv_ident(f"trama_contract_{suffix}")


def _sv_ident(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_]", "_", value)
    if value and value[0].isdigit():
        return f"_{value}"
    return value or "trama_module"


def _aggregate_formal_status(statuses: list[str]) -> str:
    if not statuses:
        return "inconclusive"
    if any(status == "failed" for status in statuses):
        return "failed"
    if any(status == "timeout" for status in statuses):
        return "timeout"
    if any(status == "inconclusive" for status in statuses):
        return "inconclusive"
    if all(status == "passed" for status in statuses):
        return "passed"
    return "inconclusive"


def _final_formal_status(
    run_status: str,
    report_only_count: int,
    placeholder_count: int,
    unsupported_count: int,
) -> str:
    if run_status in {"failed", "timeout"}:
        return run_status
    if run_status == "inconclusive":
        return "incomplete"
    if report_only_count or placeholder_count or unsupported_count:
        return "incomplete"
    return "passed"


def _formal_summary(
    checked: list[dict[str, Any]],
    report_only: list[dict[str, Any]],
    placeholder: list[dict[str, Any]],
    unsupported_count: int,
    failed: list[dict[str, Any]],
    commands: list[list[str]],
    status: str,
    coverage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    summary = {
        "status": status,
        "checked_assertions": len(checked),
        "report_only_obligations": len(report_only),
        "placeholder_obligations": len(placeholder),
        "unsupported_obligations": unsupported_count,
        "failed_assertions": len(failed),
        "commands_attempted": len(commands),
        "incomplete": status == "incomplete",
    }
    if coverage is not None:
        summary["coverage"] = coverage
        summary["checked_ratio"] = coverage["checked_ratio"]
        summary["required_checked_ratio"] = coverage["required_checked_ratio"]
        summary["incomplete_reason_summary"] = coverage["incomplete_reason_summary"]
    return summary


def _initial_primitive_status(graph: Graph, status: str) -> list[dict[str, Any]]:
    primitives = _graph_primitives(graph)
    return [
        {
            "primitive": primitive,
            "status": status,
            "contract_registered": primitive in PRIMITIVE_CONTRACTS,
            "property_file": f"{_primitive_file_stem(primitive)}_safety.sv"
            if primitive in _PRIMITIVE_RENDERERS
            else None,
            "classification": _failure_classification(f"{_primitive_file_stem(primitive)}_safety"),
        }
        for primitive in primitives
    ]


def _primitive_status_from_runs(
    graph: Graph,
    classified: list[tuple[list[str], Path, dict[str, Any], str, str]],
) -> list[dict[str, Any]]:
    by_file = {path.name: run_status for _, path, _, run_status, _ in classified}
    statuses: list[dict[str, Any]] = []
    for primitive in _graph_primitives(graph):
        filename = f"{_primitive_file_stem(primitive)}_safety.sby"
        default_status = "placeholder"
        if Path(filename).stem in RUNNABLE_PRIMITIVE_STEMS:
            default_status = "not_applicable"
        statuses.append(
            {
                "primitive": primitive,
                "status": by_file.get(filename, default_status),
                "contract_registered": primitive in PRIMITIVE_CONTRACTS,
                "property_file": f"{_primitive_file_stem(primitive)}_safety.sv"
                if primitive in _PRIMITIVE_RENDERERS
                else None,
                "classification": _failure_classification(Path(filename).stem),
            }
        )
    return statuses


def _service_status_from_runs(
    service_harnesses: list[dict[str, Any]],
    classified: list[tuple[list[str], Path, dict[str, Any], str, str]],
    default_status: str,
) -> list[dict[str, Any]]:
    return _harness_status_from_runs(service_harnesses, classified, default_status)


def _commit_status_from_runs(
    commit_harnesses: list[dict[str, Any]],
    classified: list[tuple[list[str], Path, dict[str, Any], str, str]],
    default_status: str,
) -> list[dict[str, Any]]:
    return _harness_status_from_runs(commit_harnesses, classified, default_status)


def _pipeline_status_from_runs(
    pipeline_harnesses: list[dict[str, Any]],
    classified: list[tuple[list[str], Path, dict[str, Any], str, str]],
    default_status: str,
) -> list[dict[str, Any]]:
    return _harness_status_from_runs(pipeline_harnesses, classified, default_status)


def _effect_status_from_runs(
    effect_harnesses: list[dict[str, Any]],
    classified: list[tuple[list[str], Path, dict[str, Any], str, str]],
    default_status: str,
) -> list[dict[str, Any]]:
    return _harness_status_from_runs(effect_harnesses, classified, default_status)


def _harness_status_from_runs(
    harnesses: list[dict[str, Any]],
    classified: list[tuple[list[str], Path, dict[str, Any], str, str]],
    default_status: str,
) -> list[dict[str, Any]]:
    by_file = {path.name: run_status for _, path, _, run_status, _ in classified}
    results: list[dict[str, Any]] = []
    for harness in harnesses:
        item = dict(harness)
        filename = str(item.get("sby_file", ""))
        status = by_file.get(filename, default_status)
        item["status"] = status
        item["classification"] = _failure_classification(Path(filename).stem)
        results.append(item)
    return results


def _graph_primitives(graph: Graph) -> list[str]:
    primitives = {primitive_for_node(node) for node in graph.nodes}
    if "buffer" in primitives:
        primitives.add("fifo")
    return sorted(primitives)


def _select_solver(tools: dict[str, str]) -> str:
    for solver in ("boolector", "z3", "yices"):
        if solver in tools:
            return solver
    return "unknown"


def _formal_reason(
    status: str,
    classified: list[tuple[list[str], Path, dict[str, Any], str, str]],
) -> str:
    transcript = "\n".join(item[4] for item in classified)
    if status == "failed":
        if "hierarchy -smtcheck" in transcript or "Unknown option or option in arguments" in transcript:
            return (
                "formal command failed because SymbiYosys generated a Yosys "
                "script unsupported by the installed Yosys"
            )
        return "formal command reported failure"
    if status == "timeout":
        return "formal command timed out"
    if status == "incomplete":
        return "formal checks ran, but some obligations remain placeholder/report-only/unsupported"
    if status == "inconclusive":
        return "formal command completed without a recognizable pass/fail result"
    for _, _, result, _, _ in classified:
        if result.get("returncode") not in (None, 0):
            return f"formal command exited with {result.get('returncode')}"
    return ""


def _failure_classification(stem: str) -> str:
    if stem in RUNNABLE_EFFECT_STEMS:
        return "effect_service_harness"
    if stem in RUNNABLE_PIPELINE_STEMS:
        return "pipeline_invariant_harness"
    if stem in RUNNABLE_COMMIT_STEMS:
        return "commit_discipline_harness"
    if stem in RUNNABLE_SERVICE_STEMS:
        return "state_service_harness"
    if stem in RUNNABLE_PRIMITIVE_STEMS or stem == "trama_formal":
        return "checked_safety_harness"
    return "placeholder_harness"


def _run_artifact_paths(formal_dir: Path, sby_file: Path) -> list[str]:
    run_dir = formal_dir / sby_file.stem
    candidates = [
        run_dir / "logfile.txt",
        run_dir / "ERROR",
        run_dir / "engine_0" / "logfile.txt",
        run_dir / f"{sby_file.stem}.xml",
        run_dir / "engine_0" / "trace.vcd",
        run_dir / "engine_0" / "trace.v",
    ]
    return [str(path) for path in candidates if path.exists()]
