from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from . import __version__
from .model import Graph, Node


@dataclass(frozen=True)
class PrimitiveContract:
    primitive: str
    inputs: list[str]
    outputs: list[str]
    token_rule: str
    allowed_token_ratio: str
    ordering: str
    backpressure: str
    nondeterministic: bool
    safety: list[str]
    liveness_assumptions: list[str]
    boundedness_assumptions: list[str]
    unsupported_properties: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


PRIMITIVE_CONTRACTS: dict[str, PrimitiveContract] = {
    "source": PrimitiveContract(
        primitive="source",
        inputs=[],
        outputs=["out"],
        token_rule="external environment supplies zero or more tokens to one output stream",
        allowed_token_ratio="external:1",
        ordering="preserve fixture/environment token order",
        backpressure="source may provide a token only when the output channel can accept it",
        nondeterministic=True,
        safety=[
            "source tokens originate only at declared graph inputs",
            "source does not duplicate fixture tokens",
            "source does not reorder fixture tokens",
        ],
        liveness_assumptions=["environment eventually provides declared input tokens"],
        boundedness_assumptions=["source output channel capacity is finite and obeyed"],
        unsupported_properties=["unbounded environment fairness is not proven"],
    ),
    "sink": PrimitiveContract(
        primitive="sink",
        inputs=["in"],
        outputs=[],
        token_rule="one accepted input token is collected as one external output observation",
        allowed_token_ratio="1:external",
        ordering="preserve input token order in the output observation stream",
        backpressure="sink may backpressure upstream while collecting the output token",
        nondeterministic=False,
        safety=[
            "sink output observations correspond to accepted input tokens",
            "sink does not duplicate observed tokens",
            "sink does not silently discard graph outputs",
        ],
        liveness_assumptions=["external observer eventually accepts output tokens"],
        boundedness_assumptions=["sink observation storage is finite in generated tests"],
        unsupported_properties=["unbounded observer liveness is not proven"],
    ),
    "map": PrimitiveContract(
        primitive="map",
        inputs=["in"],
        outputs=["out"],
        token_rule="each accepted input token produces exactly one output token",
        allowed_token_ratio="1:1",
        ordering="preserve input order",
        backpressure="downstream backpressure prevents new output acceptance and may stop input acknowledgement",
        nondeterministic=False,
        safety=[
            "no output without an input",
            "one output per accepted input",
            "no token duplication beyond the declared one-to-one mapping",
            "pure function units do not hide effects",
        ],
        liveness_assumptions=["downstream eventually acknowledges accepted outputs"],
        boundedness_assumptions=["output channel capacity is finite and obeyed"],
        unsupported_properties=["data equality is proven only for supported simple functions"],
    ),
    "function_unit": PrimitiveContract(
        primitive="function_unit",
        inputs=["in"],
        outputs=["out"],
        token_rule="each accepted input token produces exactly one transformed output token",
        allowed_token_ratio="1:1",
        ordering="preserve input order unless the operator declares an ordering domain",
        backpressure="downstream backpressure propagates to the input side",
        nondeterministic=False,
        safety=[
            "no output without an input",
            "one output per accepted input",
            "operator-local metadata describes any state or ordering domain",
        ],
        liveness_assumptions=["downstream eventually acknowledges accepted outputs"],
        boundedness_assumptions=["operator-local storage remains bounded"],
        unsupported_properties=["arbitrary data-function equivalence is not proven"],
    ),
    "filter": PrimitiveContract(
        primitive="filter",
        inputs=["in"],
        outputs=["out"],
        token_rule="each accepted input token produces zero or one output token",
        allowed_token_ratio="1:0..1",
        ordering="preserve order among tokens that pass the predicate",
        backpressure="passing tokens observe downstream backpressure; dropped tokens may be acknowledged without output",
        nondeterministic=False,
        safety=[
            "no output without an input",
            "at most one output per accepted input",
            "predicate decisions are reflected in pass/drop accounting",
        ],
        liveness_assumptions=["predicate evaluation completes and downstream accepts passing outputs"],
        boundedness_assumptions=["drop/pass accounting remains bounded by accepted inputs"],
        unsupported_properties=["arbitrary predicate data equivalence is not proven"],
    ),
    "fork2": PrimitiveContract(
        primitive="fork2",
        inputs=["in"],
        outputs=["left", "right"],
        token_rule="each accepted input token creates exactly one token on each output",
        allowed_token_ratio="1:2",
        ordering="preserve input order independently on both outputs",
        backpressure="input acknowledgement waits until both outputs can accept or obligations are internally stored",
        nondeterministic=False,
        safety=[
            "upstream is not acknowledged before both downstream obligations are satisfied or stored",
            "one input creates one left output and one right output",
            "no extra duplicate output beyond the declared fork behavior",
        ],
        liveness_assumptions=["both downstream consumers eventually acknowledge"],
        boundedness_assumptions=["any internal fork obligation storage remains bounded"],
        unsupported_properties=["unbounded downstream fairness is not proven"],
    ),
    "join2": PrimitiveContract(
        primitive="join2",
        inputs=["a", "b"],
        outputs=["out"],
        token_rule="one output token requires one accepted token from each input",
        allowed_token_ratio="2:1",
        ordering="preserve pairwise input order",
        backpressure="downstream backpressure prevents pair emission and therefore input acknowledgement",
        nondeterministic=False,
        safety=[
            "no output without both inputs",
            "no input token is consumed twice for one output",
            "each output corresponds to exactly one transaction from each input",
        ],
        liveness_assumptions=["both inputs and downstream eventually participate"],
        boundedness_assumptions=["join input holding registers remain bounded"],
        unsupported_properties=["unbounded pair formation liveness is not proven"],
    ),
    "join3": PrimitiveContract(
        primitive="join3",
        inputs=["a", "b", "c"],
        outputs=["out"],
        token_rule="one output token requires one accepted token from each of three inputs",
        allowed_token_ratio="3:1",
        ordering="preserve tuple order by input position",
        backpressure="downstream backpressure prevents tuple emission and therefore input acknowledgement",
        nondeterministic=False,
        safety=[
            "no output without all three inputs",
            "no input token is consumed twice for one output",
            "each output corresponds to exactly one transaction from each input",
        ],
        liveness_assumptions=["all inputs and downstream eventually participate"],
        boundedness_assumptions=["join input holding registers remain bounded"],
        unsupported_properties=["unbounded tuple formation liveness is not proven"],
    ),
    "merge2": PrimitiveContract(
        primitive="merge2",
        inputs=["left", "right"],
        outputs=["out"],
        token_rule="each output token corresponds to exactly one accepted input token",
        allowed_token_ratio="2x1:1",
        ordering="preserve per-input order; cross-input order follows the declared policy",
        backpressure="downstream backpressure prevents accepting the selected input",
        nondeterministic=True,
        safety=[
            "every output comes from one valid input",
            "no token is created",
            "no accepted input token is duplicated",
            "arbitration policy is explicit",
        ],
        liveness_assumptions=["fair policies require bounded fairness assumptions"],
        boundedness_assumptions=["merge arbitration state remains bounded"],
        unsupported_properties=["global no-loss under unbounded unfair environments is not proven"],
    ),
    "fifo": PrimitiveContract(
        primitive="fifo",
        inputs=["in"],
        outputs=["out"],
        token_rule="each pushed token is popped at most once and in FIFO order",
        allowed_token_ratio="1:1",
        ordering="preserve FIFO order",
        backpressure="full FIFO backpressures input; empty FIFO withholds output",
        nondeterministic=False,
        safety=[
            "cannot read when empty",
            "cannot write when full",
            "occupancy never exceeds depth",
            "occupancy never goes below zero",
            "ordering is preserved",
        ],
        liveness_assumptions=["downstream eventually pops stored tokens"],
        boundedness_assumptions=["depth is a finite positive integer"],
        unsupported_properties=["eventual output is bounded-assumption only in v1.6"],
    ),
    "buffer": PrimitiveContract(
        primitive="buffer",
        inputs=["in"],
        outputs=["out"],
        token_rule="bounded FIFO storage accepts and emits each token exactly once",
        allowed_token_ratio="1:1",
        ordering="preserve FIFO order",
        backpressure="full buffer backpressures input; empty buffer withholds output",
        nondeterministic=False,
        safety=[
            "cannot read when empty",
            "cannot write when full",
            "occupancy never exceeds declared depth",
            "occupancy never goes below zero",
            "ordering is preserved",
        ],
        liveness_assumptions=["downstream eventually accepts stored tokens"],
        boundedness_assumptions=["declared depth is finite and positive"],
        unsupported_properties=["unbounded eventual delivery is not proven"],
    ),
    "delay": PrimitiveContract(
        primitive="delay",
        inputs=["in"],
        outputs=["out"],
        token_rule="initial token plus delayed input tokens are emitted in order",
        allowed_token_ratio="1:1 with optional initial token",
        ordering="preserve delayed order",
        backpressure="downstream backpressure stalls delayed emission",
        nondeterministic=False,
        safety=[
            "no output except initial token or previously accepted input",
            "delay storage does not underflow",
            "delay storage does not overflow",
        ],
        liveness_assumptions=["downstream eventually acknowledges delayed outputs"],
        boundedness_assumptions=["delay storage capacity is finite"],
        unsupported_properties=["feedback-loop progress requires separate proof"],
    ),
    "route": PrimitiveContract(
        primitive="route",
        inputs=["in"],
        outputs=["left", "right"],
        token_rule="each input token is sent to exactly one selected output",
        allowed_token_ratio="1:1 of N outputs",
        ordering="preserve order within each selected output stream",
        backpressure="selected output backpressure stalls the input token",
        nondeterministic=False,
        safety=[
            "no output without an input",
            "exactly one output branch receives each accepted input",
            "routing decision is explicit",
        ],
        liveness_assumptions=["selected downstream output eventually acknowledges"],
        boundedness_assumptions=["routing control and branch storage remain bounded"],
        unsupported_properties=["arbitrary predicate equivalence is not proven"],
    ),
    "arbiter": PrimitiveContract(
        primitive="arbiter",
        inputs=["requests"],
        outputs=["grant"],
        token_rule="one grant corresponds to one valid selected request",
        allowed_token_ratio="N:1",
        ordering="ordering follows the declared arbitration policy",
        backpressure="grant backpressure stalls request acceptance",
        nondeterministic=True,
        safety=[
            "no grant without a request",
            "at most one selected request per grant",
            "arbitration policy is explicit",
        ],
        liveness_assumptions=["fair arbitration requires bounded fairness assumptions"],
        boundedness_assumptions=["arbiter state is finite"],
        unsupported_properties=["unbounded starvation-freedom is not proven"],
    ),
    "drop": PrimitiveContract(
        primitive="drop",
        inputs=["in"],
        outputs=[],
        token_rule="each accepted input token is explicitly consumed and produces no output",
        allowed_token_ratio="1:0",
        ordering="accepted tokens are dropped in input order",
        backpressure="drop acknowledges only valid input transactions",
        nondeterministic=False,
        safety=[
            "drop has no output",
            "drop consumes only valid input tokens",
            "discard is explicit in the graph",
        ],
        liveness_assumptions=["upstream eventually offers tokens if tokens are expected"],
        boundedness_assumptions=["drop has no unbounded storage"],
        unsupported_properties=["environment progress is not proven"],
    ),
}


ONE_TO_ONE_FUNCTION_KINDS = {
    "Commit",
    "Decode",
    "ExecuteAlu",
    "Map",
    "ReadOperands",
    "ServiceCall",
    "SpeculativeTag",
}


def primitive_for_node(node: Node) -> str:
    if node.kind == "Input":
        return "source"
    if node.kind == "Output":
        return "sink"
    if node.kind == "Filter":
        return "filter"
    if node.kind == "Fork":
        return "fork2"
    if node.kind.startswith("Join"):
        arity = int(node.metadata.get("arity", 2))
        return "join3" if arity == 3 else "join2"
    if node.kind == "Merge":
        return "merge2"
    if node.kind == "Buffer":
        return "buffer"
    if node.kind == "Drop":
        return "drop"
    if node.kind in ONE_TO_ONE_FUNCTION_KINDS:
        return "map" if node.kind == "Map" else "function_unit"
    return "function_unit"


def contract_for_node(node: Node) -> PrimitiveContract:
    primitive = primitive_for_node(node)
    contract = PRIMITIVE_CONTRACTS.get(primitive, PRIMITIVE_CONTRACTS["function_unit"])
    if primitive == "buffer":
        depth = node.metadata.get("depth")
        if depth is not None:
            return replace(
                contract,
                boundedness_assumptions=[
                    f"declared depth is finite and positive: depth={depth}",
                    "runtime occupancy is constrained to the declared depth",
                ],
            )
    if primitive == "merge2":
        policy = node.metadata.get("policy")
        if policy is not None:
            return replace(
                contract,
                ordering=f"preserve per-input order; cross-input order follows policy={policy}",
            )
    return contract


def contracts_for_graph(
    graph: Graph,
    *,
    source_file: str | None = None,
    entry: str | None = None,
    include_registry: bool = True,
) -> dict[str, Any]:
    instances: list[dict[str, Any]] = []
    for node in graph.nodes:
        primitive = primitive_for_node(node)
        contract = contract_for_node(node)
        instances.append(
            {
                "id": node.id,
                "node_kind": node.kind,
                "primitive": primitive,
                "semantic_versions": _semantic_versions(node),
                "contract": contract.to_dict(),
            }
        )

    result: dict[str, Any] = {
        "design": graph.name,
        "entry": entry or graph.function,
        "source_file": source_file,
        "trama_version": __version__,
        "instances": instances,
        "summary": {
            "instance_count": len(instances),
            "primitives_used": sorted({item["primitive"] for item in instances}),
        },
    }
    if include_registry:
        result["registry"] = {
            name: contract.to_dict()
            for name, contract in sorted(PRIMITIVE_CONTRACTS.items())
        }
    return result


def write_contracts_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _semantic_versions(node: Node) -> list[str]:
    versions: list[str] = []
    semantics = node.metadata.get("semantics")
    if isinstance(semantics, str):
        versions.append(semantics)
    semantic_versions = node.metadata.get("semantic_versions")
    if isinstance(semantic_versions, list):
        for item in semantic_versions:
            if isinstance(item, str) and item not in versions:
                versions.append(item)
    return versions
