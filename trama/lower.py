from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List

from .diagnostics import LoweringError
from .linearity import validate_linear_stream_usage
from .model import Channel, FunctionDef, Graph, Node, Param, PortRef, Program
from .parser_utils import parse_call, split_pipeline, split_top_level


DEFAULT_PROTOCOL = "Bundled4Phase"


@dataclass
class Endpoint:
    node: str
    port: str
    payload_type: str
    next_capacity: int = 1


class GraphBuilder:
    def __init__(self, program: Program, function: FunctionDef):
        self.program = program
        self.function = function
        self.nodes: List[Node] = []
        self.channels: List[Channel] = []
        self.node_counts: Dict[str, int] = {}
        self.channel_count = 0

    def add_node(
        self,
        kind: str,
        label: str | None = None,
        inputs: list[str] | None = None,
        outputs: list[str] | None = None,
        metadata: dict[str, object] | None = None,
        preferred_id: str | None = None,
    ) -> Node:
        node_id = preferred_id or self._next_node_id(kind.lower())
        node = Node(
            id=node_id,
            kind=kind,
            label=label or node_id,
            inputs=inputs or [],
            outputs=outputs or [],
            metadata=metadata or {},
        )
        self.nodes.append(node)
        return node

    def connect(
        self,
        source: Endpoint,
        target_node: str,
        target_port: str,
        capacity: int | None = None,
    ) -> Channel:
        channel = Channel(
            id=f"c{self.channel_count}",
            source=PortRef(source.node, source.port),
            target=PortRef(target_node, target_port),
            payload_type=source.payload_type,
            protocol=DEFAULT_PROTOCOL,
            capacity=capacity if capacity is not None else source.next_capacity,
        )
        self.channel_count += 1
        self.channels.append(channel)
        return channel

    def graph(self) -> Graph:
        return Graph(
            name=self.function.name,
            function=self.function.name,
            type_defs=self.program.types,
            nodes=self.nodes,
            channels=self.channels,
        )

    def _next_node_id(self, prefix: str) -> str:
        count = self.node_counts.get(prefix, 0)
        self.node_counts[prefix] = count + 1
        return f"{prefix}_{count}"


def lower_program(program: Program, entry: str | None = None) -> Graph:
    function = _select_entry(program, entry)
    _check_effect_safety(function)

    stream_params = [param for param in function.params if is_stream_type(param.type)]
    if not stream_params:
        raise LoweringError(f"entry function {function.name} has no Stream parameters")
    if not is_stream_type(function.return_type):
        raise LoweringError(f"entry function {function.name} must return a Stream")

    builder = GraphBuilder(program, function)
    inputs = _create_input_nodes(builder, stream_params)
    current = _lower_body(builder, function.body, inputs)

    output_node = builder.add_node(
        "Output",
        preferred_id="output",
        inputs=["in"],
        metadata={"type": stream_payload(function.return_type), "external_output": True},
    )
    builder.connect(current, output_node.id, "in")
    graph = builder.graph()
    validate_linear_stream_usage(graph)
    return graph


def is_stream_type(type_name: str) -> bool:
    return type_name.strip().startswith("Stream<")


def stream_payload(type_name: str) -> str:
    stripped = type_name.strip()
    if not stripped.startswith("Stream<") or not stripped.endswith(">"):
        raise LoweringError(f"expected Stream<T>, found {type_name}")
    inner = stripped[len("Stream<") : -1]
    return split_top_level(inner, ",")[0].strip()


def _select_entry(program: Program, entry: str | None) -> FunctionDef:
    if entry:
        if entry not in program.functions:
            raise LoweringError(f"entry function not found: {entry}")
        return program.functions[entry]

    candidates = [
        fn
        for fn in program.functions.values()
        if not fn.is_pure and is_stream_type(fn.return_type)
    ]
    if not candidates:
        raise LoweringError("no stream-returning entry function found")
    return candidates[-1]


def _create_input_nodes(builder: GraphBuilder, params: list[Param]) -> dict[str, Endpoint]:
    inputs: dict[str, Endpoint] = {}
    for param in params:
        payload = stream_payload(param.type)
        node = builder.add_node(
            "Input",
            preferred_id=param.name,
            outputs=["out"],
            metadata={"type": payload, "external_input": True},
        )
        inputs[param.name] = Endpoint(node.id, "out", payload)
    return inputs


def _lower_body(
    builder: GraphBuilder,
    body: str,
    inputs: dict[str, Endpoint],
) -> Endpoint:
    parts = split_pipeline(_normalize_body(body))
    if not parts:
        raise LoweringError(f"{builder.function.name}: empty stream body")

    current = _lower_source(builder, parts[0], inputs)
    for step in parts[1:]:
        current = _lower_step(builder, current, step)
    return current


def _lower_source(
    builder: GraphBuilder,
    source: str,
    inputs: dict[str, Endpoint],
) -> Endpoint:
    source = source.strip()
    if source in inputs:
        return inputs[source]

    call = parse_call(source)
    if call and call[0] in {"zip", "join"}:
        _, args = call
        if len(args) < 2:
            raise LoweringError(f"{call[0]} requires at least two streams")
        node = builder.add_node(
            f"Join{len(args)}",
            inputs=[f"in{index}" for index in range(len(args))],
            outputs=["out"],
            metadata={"operator": call[0], "arity": len(args), "semantics": "join.v0.1"},
        )
        payloads = []
        for index, arg in enumerate(args):
            stream_name = arg.strip()
            if stream_name not in inputs:
                raise LoweringError(f"unknown stream input {stream_name!r} in {call[0]}")
            endpoint = inputs[stream_name]
            payloads.append(endpoint.payload_type)
            builder.connect(endpoint, node.id, f"in{index}", capacity=1)
        return Endpoint(node.id, "out", "(" + ", ".join(payloads) + ")")

    raise LoweringError(f"unsupported stream source: {source}")


def _lower_step(builder: GraphBuilder, current: Endpoint, step: str) -> Endpoint:
    call = parse_call(step.strip())
    if not call:
        raise LoweringError(f"unsupported pipeline step: {step}")

    name, args = call
    if name == "map":
        function_ref = args[0] if args else "<missing>"
        output_type = _infer_map_output(builder, function_ref, current.payload_type)
        node = builder.add_node(
            "Map",
            inputs=["in"],
            outputs=["out"],
            metadata={"function": _compact_expr(function_ref), "semantics": "map.v0.1"},
        )
        builder.connect(current, node.id, "in")
        return Endpoint(node.id, "out", output_type)

    if name == "filter":
        predicate = args[0] if args else "<missing>"
        node = builder.add_node(
            "Filter",
            inputs=["in"],
            outputs=["out"],
            metadata={
                "predicate": _compact_expr(predicate),
                "discard": "explicit",
                "semantics": "filter.v0.1",
            },
        )
        builder.connect(current, node.id, "in")
        return Endpoint(node.id, "out", current.payload_type)

    if name == "buffer":
        depth = _parse_depth(args)
        node = builder.add_node(
            "Buffer",
            inputs=["in"],
            outputs=["out"],
            metadata={"depth": depth, "semantics": "buffer.v0.1"},
        )
        builder.connect(current, node.id, "in")
        return Endpoint(node.id, "out", current.payload_type)

    if name == "map_effect":
        effect_ref = args[0] if args else "<missing>"
        node = builder.add_node(
            "MapEffect",
            inputs=["in"],
            outputs=["out"],
            metadata={"effect": _compact_expr(effect_ref)},
        )
        builder.connect(current, node.id, "in")
        return Endpoint(node.id, "out", "Ack")

    raise LoweringError(f"unsupported pipeline operator: {name}")


def _infer_map_output(builder: GraphBuilder, function_ref: str, input_type: str) -> str:
    function_ref = function_ref.strip()
    if function_ref in builder.program.functions:
        return builder.program.functions[function_ref].return_type

    lambda_call = re.search(r"=>\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(", function_ref)
    if lambda_call:
        callee = lambda_call.group(1)
        if callee in builder.program.functions:
            return builder.program.functions[callee].return_type

    return input_type


def _parse_depth(args: list[str]) -> int:
    for arg in args:
        match = re.search(r"depth\s*=\s*(\d+)", arg)
        if match:
            return _require_positive_depth(int(match.group(1)))
    if args and args[0].strip().isdigit():
        return _require_positive_depth(int(args[0].strip()))
    raise LoweringError("buffer requires depth = N")


def _require_positive_depth(depth: int) -> int:
    if depth <= 0:
        raise LoweringError("buffer depth must be a positive compile-time integer")
    return depth


def _check_effect_safety(function: FunctionDef) -> None:
    if ".write(" not in function.body:
        return
    for param in function.params:
        if "Stream<Speculative<" in param.type or param.type.startswith("Speculative<"):
            raise LoweringError(
                "Cannot write Speculative<T> to committed architectural state. "
                "Hint: pass the value through commit_in_order before writeback."
            )


def _normalize_body(body: str) -> str:
    text = body.strip()
    if text.endswith(";"):
        text = text[:-1].strip()
    return text


def _compact_expr(expr: str) -> str:
    return " ".join(expr.strip().split())
