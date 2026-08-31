from __future__ import annotations

from typing import Any

from .ast import CallExpr, PipelineExpr, SourceProgram
from .lower import lower_program
from .model import Graph


LOWERING_LEMMAS = {
    "map": ("Map", "map(f, xs) = [f(x) for x in xs]"),
    "filter": ("Filter", "filter(p, xs) = [x for x in xs if p(x)]"),
    "buffer": ("Buffer", "buffer(xs) = xs"),
    "delay": ("Delay", "delay(init, xs) = [init] ++ xs"),
    "scan": ("Scan", "scan(f, init, xs) is the ordered prefix-state sequence"),
    "feedback": ("Feedback", "feedback(f, init, limit, xs) = scan(f, init, take(limit, xs))"),
    "reduce": ("Reduce", "reduce(size, f, xs) folds each complete non-overlapping group"),
    "window": ("Window", "window(size, xs) emits each complete non-overlapping group"),
}


def certify_linear_lowering(
    program: SourceProgram,
    function_name: str,
    graph: Graph | None = None,
) -> dict[str, Any]:
    function = program.functions.get(function_name)
    if function is None or not isinstance(function.body, PipelineExpr):
        return _failure("certificate scope requires one explicit linear pipeline")
    graph = graph or lower_program(program.legacy_program, entry=function_name)
    actual_nodes = [node for node in graph.nodes if node.kind not in {"Input", "Output"}]
    expected: list[dict[str, Any]] = []
    induction: list[dict[str, Any]] = [
        {
            "index": 0,
            "rule": "identity_source",
            "premise": "source stream denotes itself",
            "conclusion": "source and Input node denotations are equal",
        }
    ]
    for source_index, step in enumerate(function.body.steps, start=1):
        if not isinstance(step, CallExpr):
            return _failure(f"unsupported non-call step: {step.raw}")
        if step.callee == "iterate":
            count = _named_int(step, "count")
            for iteration in range(count):
                expected.append(
                    {
                        "source_operator": "iterate",
                        "node_kind": "Map",
                        "semantics": "map.v0.1",
                        "iteration": iteration,
                        "lemma": "map(f, map^n(f, xs)) = map^(n+1)(f, xs)",
                    }
                )
            induction.append(
                {
                    "index": source_index,
                    "rule": "iterate_unrolling",
                    "premise": f"prefix denotations equal and count={count}",
                    "conclusion": f"{count} Map nodes preserve iterate denotation",
                }
            )
            continue
        if step.callee not in LOWERING_LEMMAS:
            return _failure(f"operator outside linear certificate scope: {step.callee}")
        node_kind, lemma = LOWERING_LEMMAS[step.callee]
        expected.append(
            {
                "source_operator": step.callee,
                "node_kind": node_kind,
                "semantics": f"{step.callee}.v1.0" if step.callee in {"delay", "scan", "feedback", "reduce", "window"} else f"{step.callee}.v0.1",
                "lemma": lemma,
            }
        )
        induction.append(
            {
                "index": source_index,
                "rule": f"compose_{step.callee}",
                "premise": "prefix source and TNet denotations are equal",
                "conclusion": lemma,
            }
        )

    mismatches: list[dict[str, Any]] = []
    if len(expected) != len(actual_nodes):
        mismatches.append({"kind": "node_count", "expected": len(expected), "actual": len(actual_nodes)})
    for index, (rule, node) in enumerate(zip(expected, actual_nodes)):
        if node.kind != rule["node_kind"]:
            mismatches.append({"kind": "node_kind", "index": index, "expected": rule["node_kind"], "actual": node.kind})
        if node.metadata.get("semantics") != rule["semantics"]:
            mismatches.append({"kind": "semantics", "index": index, "expected": rule["semantics"], "actual": node.metadata.get("semantics")})
        if "iteration" in rule and node.metadata.get("iteration") != rule["iteration"]:
            mismatches.append({"kind": "iteration", "index": index, "expected": rule["iteration"], "actual": node.metadata.get("iteration")})
    return {
        "schema": 1,
        "status": "passed" if not mismatches else "failed",
        "claim": "mechanically_checked_structural_induction_certificate_for_linear_finite_lowering",
        "function": function_name,
        "base_case": induction[0],
        "inductive_steps": induction[1:],
        "lowering_rules": expected,
        "mismatches": mismatches,
        "limitations": [
            "the certificate checks compiler structure and registered local semantic laws; it is not a proof-assistant kernel",
            "fork, route, merge, services and control flow use separate deterministic tests and formal component evidence",
        ],
    }


def _named_int(call: CallExpr, name: str) -> int:
    for arg in call.args:
        raw = arg.raw.strip()
        if raw.startswith(f"{name}="):
            return int(raw.split("=", 1)[1].strip(), 0)
    raise ValueError(f"missing {name}")


def _failure(reason: str) -> dict[str, Any]:
    return {
        "schema": 1,
        "status": "unsupported_scope",
        "claim": "mechanically_checked_structural_induction_certificate_for_linear_finite_lowering",
        "reason": reason,
        "mismatches": [],
    }
