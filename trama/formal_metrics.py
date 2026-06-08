from __future__ import annotations

from dataclasses import dataclass
from typing import Any


CHECKED_HARNESS_STATUSES = {"passed", "failed", "timeout", "inconclusive"}
INCOMPLETE_HARNESS_STATUSES = {"timeout", "inconclusive"}


@dataclass(frozen=True)
class HarnessMetricSpec:
    prefix: str
    checked_ratio_key: str
    reason_label: str
    extra_checked_ratio_keys: tuple[str, ...] = ()


SERVICE_HARNESS_METRICS = HarnessMetricSpec(
    prefix="service",
    checked_ratio_key="service_checked_ratio",
    extra_checked_ratio_keys=("architectural_state_checked_ratio",),
    reason_label="state-service",
)
COMMIT_HARNESS_METRICS = HarnessMetricSpec(
    prefix="commit",
    checked_ratio_key="commit_checked_ratio",
    reason_label="commit-discipline",
)
PIPELINE_HARNESS_METRICS = HarnessMetricSpec(
    prefix="pipeline",
    checked_ratio_key="pipeline_checked_ratio",
    reason_label="pipeline invariant",
)
EFFECT_HARNESS_METRICS = HarnessMetricSpec(
    prefix="effect",
    checked_ratio_key="effect_checked_ratio",
    reason_label="effect/service discipline",
)


def formal_coverage_metrics(
    properties: dict[str, list[dict[str, Any]]],
    failed_assertions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    checked = len(properties.get("checked", []))
    report_only = len(properties.get("report_only", []))
    placeholder = len(properties.get("placeholder", []))
    unsupported = len(properties.get("unsupported", []))
    failed = len(failed_assertions or [])
    total = checked + report_only + placeholder + unsupported
    required = checked + placeholder + unsupported
    optional = report_only
    checked_ratio = checked / total if total else 1.0
    required_checked_ratio = checked / required if required else 1.0
    reasons: list[str] = []
    if failed:
        reasons.append(f"{failed} checked obligation(s) failed")
    if placeholder:
        reasons.append(f"{placeholder} required obligation(s) remain placeholder")
    if unsupported:
        reasons.append(f"{unsupported} required obligation(s) are unsupported")
    if report_only:
        reasons.append(f"{report_only} report-only obligation(s) are deferred")
    if not reasons:
        reasons.append("all required obligations are checked and passing")
    return {
        "total_obligations": total,
        "checked_obligations": checked,
        "report_only_obligations": report_only,
        "placeholder_obligations": placeholder,
        "unsupported_obligations": unsupported,
        "failed_obligations": failed,
        "required_obligations": required,
        "optional_obligations": optional,
        "checked_ratio": round(checked_ratio, 6),
        "required_checked_ratio": round(required_checked_ratio, 6),
        "incomplete_reason_summary": reasons,
    }


def formal_coverage_with_named_harness_metrics(
    coverage: dict[str, Any],
    harnesses: list[dict[str, Any]],
    spec: HarnessMetricSpec,
) -> dict[str, Any]:
    total = len(harnesses)
    checked = sum(1 for item in harnesses if item.get("status") in CHECKED_HARNESS_STATUSES)
    passed = sum(1 for item in harnesses if item.get("status") == "passed")
    failed = sum(1 for item in harnesses if item.get("status") == "failed")
    skipped = sum(1 for item in harnesses if str(item.get("status", "")).startswith("skipped"))
    incomplete = sum(1 for item in harnesses if item.get("status") in INCOMPLETE_HARNESS_STATUSES)
    not_requested = sum(1 for item in harnesses if item.get("status") == "not_requested")
    checked_ratio = checked / total if total else 1.0
    result = dict(coverage)
    result.update(
        {
            f"{spec.prefix}_harnesses_total": total,
            f"{spec.prefix}_harnesses_checked": checked,
            f"{spec.prefix}_harnesses_passed": passed,
            f"{spec.prefix}_harnesses_failed": failed,
            f"{spec.prefix}_harnesses_skipped": skipped,
            f"{spec.prefix}_harnesses_incomplete": incomplete,
            f"{spec.prefix}_harnesses_not_requested": not_requested,
            spec.checked_ratio_key: round(checked_ratio, 6),
        }
    )
    for key in spec.extra_checked_ratio_keys:
        result[key] = round(checked_ratio, 6)

    reasons = list(result.get("incomplete_reason_summary", []))
    if total and checked < total:
        reasons.append(f"{total - checked} {spec.reason_label} harness(es) were not checked")
    if failed:
        reasons.append(f"{failed} {spec.reason_label} harness(es) failed")
    result["incomplete_reason_summary"] = reasons
    return result


def formal_coverage_with_service_metrics(
    coverage: dict[str, Any],
    service_harnesses: list[dict[str, Any]],
) -> dict[str, Any]:
    return formal_coverage_with_named_harness_metrics(
        coverage,
        service_harnesses,
        SERVICE_HARNESS_METRICS,
    )


def formal_coverage_with_commit_metrics(
    coverage: dict[str, Any],
    commit_harnesses: list[dict[str, Any]],
) -> dict[str, Any]:
    return formal_coverage_with_named_harness_metrics(
        coverage,
        commit_harnesses,
        COMMIT_HARNESS_METRICS,
    )


def formal_coverage_with_pipeline_metrics(
    coverage: dict[str, Any],
    pipeline_harnesses: list[dict[str, Any]],
) -> dict[str, Any]:
    return formal_coverage_with_named_harness_metrics(
        coverage,
        pipeline_harnesses,
        PIPELINE_HARNESS_METRICS,
    )


def formal_coverage_with_effect_metrics(
    coverage: dict[str, Any],
    effect_harnesses: list[dict[str, Any]],
) -> dict[str, Any]:
    return formal_coverage_with_named_harness_metrics(
        coverage,
        effect_harnesses,
        EFFECT_HARNESS_METRICS,
    )


def formal_coverage_with_harness_metrics(
    coverage: dict[str, Any],
    service_harnesses: list[dict[str, Any]],
    commit_harnesses: list[dict[str, Any]],
    pipeline_harnesses: list[dict[str, Any]],
    effect_harnesses: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    result = formal_coverage_with_pipeline_metrics(
        formal_coverage_with_commit_metrics(
            formal_coverage_with_service_metrics(coverage, service_harnesses),
            commit_harnesses,
        ),
        pipeline_harnesses,
    )
    if effect_harnesses is not None:
        result = formal_coverage_with_effect_metrics(result, effect_harnesses)
    return result


def formal_completeness_summary(
    *,
    status: str,
    coverage: dict[str, Any],
    failed_assertions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    failed_assertion_count = len(failed_assertions or [])
    criteria = [
        _criterion(
            "FORMAL_RUN_PASSED",
            status == "passed",
            f"formal status is {status}",
        ),
        _criterion(
            "NO_FAILED_ASSERTIONS",
            failed_assertion_count == 0,
            f"{failed_assertion_count} failed assertion(s)",
        ),
        _criterion(
            "NO_PLACEHOLDER_OBLIGATIONS",
            int(coverage.get("placeholder_obligations") or 0) == 0,
            f"{coverage.get('placeholder_obligations')} placeholder obligation(s)",
        ),
        _criterion(
            "NO_UNSUPPORTED_OBLIGATIONS",
            int(coverage.get("unsupported_obligations") or 0) == 0,
            f"{coverage.get('unsupported_obligations')} unsupported obligation(s)",
        ),
        _criterion(
            "NO_REPORT_ONLY_OBLIGATIONS",
            int(coverage.get("report_only_obligations") or 0) == 0,
            f"{coverage.get('report_only_obligations')} report-only obligation(s)",
        ),
        _criterion(
            "ALL_REQUIRED_OBLIGATIONS_CHECKED",
            float(coverage.get("required_checked_ratio") or 0.0) == 1.0,
            f"required_checked_ratio={coverage.get('required_checked_ratio')}",
        ),
        _criterion(
            "ALL_OBLIGATIONS_CHECKED",
            float(coverage.get("checked_ratio") or 0.0) == 1.0,
            f"checked_ratio={coverage.get('checked_ratio')}",
        ),
        _ratio_criterion("ALL_STATE_SERVICE_HARNESSES_CHECKED", coverage, "service_checked_ratio"),
        _ratio_criterion("ALL_COMMIT_HARNESSES_CHECKED", coverage, "commit_checked_ratio"),
        _ratio_criterion("ALL_PIPELINE_HARNESSES_CHECKED", coverage, "pipeline_checked_ratio"),
        _ratio_criterion("ALL_EFFECT_HARNESSES_CHECKED", coverage, "effect_checked_ratio"),
        _criterion(
            "UNBOUNDED_LIVENESS_AND_FAIRNESS_PROVEN",
            False,
            "unbounded liveness/fairness remain report-only in the current flow",
        ),
        _criterion(
            "FULL_DESIGN_EQUIVALENCE_PROVEN",
            False,
            "TestCPU final-state/reference equivalence is simulation-level, not a complete SVA proof",
        ),
    ]
    blockers = [criterion["reason"] for criterion in criteria if criterion["status"] != "passed"]
    complete = not blockers
    return {
        "status": "complete" if complete else "not_complete",
        "claim": "complete_formal_proof" if complete else "bounded_local_formal_only",
        "criteria": criteria,
        "blockers": blockers,
        "limitations": [
            "Do not claim full formal CPU correctness until every criterion is passed.",
            "Current runnable checks are bounded local safety harnesses.",
            "Simulation/reference matching remains evidence, not a formal proof.",
        ],
    }


def _ratio_criterion(check_id: str, coverage: dict[str, Any], key: str) -> dict[str, str]:
    if key not in coverage:
        return _criterion(check_id, True, f"{key}=not_applicable")
    value = float(coverage.get(key) or 0.0)
    return _criterion(check_id, value == 1.0, f"{key}={coverage.get(key)}")


def _criterion(check_id: str, passed: bool, reason: str) -> dict[str, str]:
    return {
        "id": check_id,
        "status": "passed" if passed else "failed",
        "reason": reason,
    }
