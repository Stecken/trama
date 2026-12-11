from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List

from .diagnostics import LoweringError
from .effects import validate_effects_and_services
from .linearity import validate_linear_stream_usage
from .model import Channel, FunctionDef, Graph, Node, Param, PortRef, Program
from .parser_utils import parse_call, split_pipeline, split_top_level
from .resource_types import SERVICE_TYPES, is_identity, resource_kinds
from .scalar_uint import parse_scalar_uint_map, parse_scalar_uint_predicate


DEFAULT_PROTOCOL = "Bundled4Phase"
MERGE_POLICIES = {"PriorityLeft", "PriorityRight", "Fair"}
RESERVED_MERGE_POLICIES = {"RoundRobin"}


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
        self.service_instances = {
            param.name: param.type.strip()
            for param in function.params
            if param.type.strip() in SERVICE_TYPES
        }
        if re.search(r"\bregs0\b", function.body):
            self.service_instances.setdefault("regs0", "RegFile")
        if re.search(r"\bmem0\b", function.body):
            self.service_instances.setdefault("mem0", "MemoryService")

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
            service_instances=self.service_instances,
        )

    def _next_node_id(self, prefix: str) -> str:
        count = self.node_counts.get(prefix, 0)
        self.node_counts[prefix] = count + 1
        return f"{prefix}_{count}"


def lower_program(program: Program, entry: str | None = None) -> Graph:
    function = _select_entry(program, entry)
    _check_effect_safety(program, function)

    stream_params = [param for param in function.params if is_stream_type(param.type)]
    if not stream_params:
        raise LoweringError(f"entry function {function.name} has no Stream parameters")
    if not is_stream_type(function.return_type):
        raise LoweringError(f"entry function {function.name} must return a Stream")

    builder = GraphBuilder(program, function)
    for param in [*stream_params, Param("output", function.return_type)]:
        if resource_kinds(stream_payload(param.type), program.types) & SERVICE_TYPES:
            raise LoweringError("service handles are parameters and cannot travel in a stream")
    inputs = _create_input_nodes(builder, stream_params)
    current = _lower_body(builder, function.body, inputs)
    declared = stream_payload(function.return_type)
    same_payload = re.sub(r"\s+", "", declared) == re.sub(r"\s+", "", current.payload_type)
    if not same_payload and (resource_kinds(current.payload_type, program.types) or resource_kinds(declared, program.types)):
        raise LoweringError("entry return type changes a protected payload")

    output_node = builder.add_node(
        "Output",
        preferred_id="output",
        inputs=["in"],
        metadata={"type": stream_payload(function.return_type), "external_output": True},
    )
    builder.connect(current, output_node.id, "in")
    graph = builder.graph()
    for node in graph.nodes:
        node.metadata.setdefault("source_file", program.filename)
        node.metadata.setdefault("source_span", list(function.source_span))
    validate_effects_and_services(graph)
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
    text = _normalize_body(body)
    if not text:
        raise LoweringError(f"{builder.function.name}: empty stream body")

    statements = _split_body_statements(text)
    if not statements:
        raise LoweringError(f"{builder.function.name}: empty stream body")

    if len(statements) == 1 and not _is_resource_statement(statements[0]):
        return _lower_expression(builder, statements[0], inputs)

    env = dict(inputs)
    for statement in statements[:-1]:
        _lower_statement(builder, statement, env)
    final = statements[-1]
    if _is_drop_statement(final):
        raise LoweringError("drop consumes a stream and cannot be used as a function result")
    if final.startswith("let "):
        raise LoweringError("entry function body must end with a stream expression")
    return _lower_expression(builder, final, env)


def _lower_expression(
    builder: GraphBuilder,
    expr: str,
    env: dict[str, Endpoint],
) -> Endpoint:
    parts = split_pipeline(expr)
    if not parts:
        raise LoweringError(f"{builder.function.name}: empty stream expression")

    current = _lower_source(builder, parts[0], env)
    for step in parts[1:]:
        current = _lower_step(builder, current, step)
    return current


def _lower_statement(
    builder: GraphBuilder,
    statement: str,
    env: dict[str, Endpoint],
) -> None:
    statement = statement.strip()
    fork_match = re.fullmatch(
        r"let\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*=\s*fork\s*\((.*)\)",
        statement,
        re.S,
    )
    if fork_match:
        left_name, right_name, source_expr = fork_match.groups()
        left, right = _lower_fork(builder, source_expr, env)
        env[left_name] = left
        env[right_name] = right
        return

    route_match = re.fullmatch(
        r"let\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*=\s*route\s*\((.*)\)",
        statement,
        re.S,
    )
    if route_match:
        left_name, right_name, args_text = route_match.groups()
        args = split_top_level(args_text, ",", type_arguments=False)
        if len(args) != 2:
            raise LoweringError("route expects one stream and one predicate")
        source = _lower_expression(builder, args[0], env)
        node = builder.add_node(
            "Route", inputs=["in"], outputs=["true", "false"],
            metadata={"semantics": "route.v1.0", "predicate": _compact_expr(args[1]),
                      **_named_scalar_map_body(builder, args[1].strip(), source.payload_type)},
        )
        builder.connect(source, node.id, "in")
        env[left_name] = Endpoint(node.id, "true", source.payload_type)
        env[right_name] = Endpoint(node.id, "false", source.payload_type)
        return

    let_match = re.fullmatch(r"let\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)", statement, re.S)
    if let_match:
        name, expr = let_match.groups()
        env[name] = _lower_expression(builder, expr, env)
        return

    if _is_drop_statement(statement):
        call = parse_call(statement)
        assert call is not None
        _lower_drop(builder, call[1], env)
        return

    raise LoweringError(f"unsupported statement: {statement}")


def _lower_fork(
    builder: GraphBuilder,
    source_expr: str,
    env: dict[str, Endpoint],
) -> tuple[Endpoint, Endpoint]:
    source = _lower_expression(builder, source_expr, env)
    if resource_kinds(source.payload_type, builder.program.types):
        raise LoweringError("fork requires a copyable payload")
    node = builder.add_node(
        "Fork",
        inputs=["in"],
        outputs=["out0", "out1"],
        metadata={"semantics": "fork.v0.3", "arity": 2},
    )
    builder.connect(source, node.id, "in")
    return (
        Endpoint(node.id, "out0", source.payload_type),
        Endpoint(node.id, "out1", source.payload_type),
    )


def _lower_drop(
    builder: GraphBuilder,
    args: list[str],
    env: dict[str, Endpoint],
) -> None:
    if len(args) != 1:
        raise LoweringError("drop expects exactly one stream")
    source = _lower_expression(builder, args[0], env)
    node = builder.add_node(
        "Drop",
        inputs=["in"],
        outputs=[],
        metadata={"semantics": "drop.v0.3", "explicit_drop": True},
    )
    builder.connect(source, node.id, "in")


def _lower_source(
    builder: GraphBuilder,
    source: str,
    inputs: dict[str, Endpoint],
) -> Endpoint:
    source = source.strip()
    if source in inputs:
        return inputs[source]

    call = parse_call(source)
    if call and call[0] == "fork":
        raise LoweringError("fork must be bound with let (a, b) = fork(stream)")
    if call and call[0] == "drop":
        raise LoweringError("drop consumes a stream and produces no output")
    if call and call[0] == "merge":
        return _lower_merge(builder, call[1], inputs)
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


def _lower_merge(
    builder: GraphBuilder,
    args: list[str],
    env: dict[str, Endpoint],
) -> Endpoint:
    stream_args: list[str] = []
    policy: str | None = None
    for arg in args:
        match = re.fullmatch(r"policy\s*=\s*([A-Za-z_][A-Za-z0-9_]*)", arg.strip())
        if match:
            policy = match.group(1)
        else:
            stream_args.append(arg)

    if policy is None:
        raise LoweringError("merge requires an explicit policy")
    if policy in RESERVED_MERGE_POLICIES:
        raise LoweringError(f"merge policy {policy} is reserved for a later TRAMA version")
    if policy not in MERGE_POLICIES:
        raise LoweringError(f"unsupported merge policy: {policy}")
    if len(stream_args) != 2:
        raise LoweringError("merge in v0.3 requires exactly two input streams")

    left = _lower_expression(builder, stream_args[0], env)
    right = _lower_expression(builder, stream_args[1], env)
    if left.payload_type != right.payload_type:
        raise LoweringError(
            "merge input stream types must match; "
            f"found {left.payload_type} and {right.payload_type}"
        )

    node = builder.add_node(
        "Merge",
        inputs=["in0", "in1"],
        outputs=["out"],
        metadata={"semantics": "merge.v0.3", "policy": policy},
    )
    builder.connect(left, node.id, "in0")
    builder.connect(right, node.id, "in1")
    return Endpoint(node.id, "out", left.payload_type)


def _lower_step(builder: GraphBuilder, current: Endpoint, step: str) -> Endpoint:
    step = step.strip()
    if step == "commit_in_order":
        return _lower_commit_in_order(builder, current)
    if step == "decode":
        return _lower_decode(builder, current)
    if step == "execute_alu":
        return _lower_execute_alu(builder, current)

    call = parse_call(step)
    if not call:
        raise LoweringError(f"unsupported pipeline step: {step}")

    name, args = call
    protected = resource_kinds(current.payload_type, builder.program.types)
    if protected and name in {"delay", "scan", "feedback", "reduce", "iterate"}:
        raise LoweringError(f"{name} cannot create or update a protected payload")
    if name == "map":
        function_ref = args[0] if args else "<missing>"
        if protected and not is_identity(function_ref):
            raise LoweringError("pure map cannot convert a protected payload")
        if _contains_service_call(function_ref):
            raise LoweringError(
                "service call inside pure map is forbidden; use map_effect for effects"
            )
        if _is_speculative_tag_expr(function_ref):
            node = builder.add_node(
                "SpeculativeTag",
                inputs=["in"],
                outputs=["out"],
                metadata={
                    "semantics": "speculative_tag.v0.7",
                    "function": _compact_expr(function_ref),
                    "input_value_state": value_state(current.payload_type),
                    "output_value_state": "speculative",
                },
                preferred_id=builder._next_node_id("speculative_tag"),
            )
            builder.connect(current, node.id, "in")
            return Endpoint(node.id, "out", f"Speculative<{current.payload_type}>")
        output_type = _infer_map_output(builder, function_ref, current.payload_type)
        if is_effect_type(output_type):
            raise LoweringError("Effect<T> cannot be treated as a plain T; use map_effect")
        if not protected and resource_kinds(output_type, builder.program.types):
            raise LoweringError("pure map cannot manufacture a protected payload")
        node = builder.add_node(
            "Map",
            inputs=["in"],
            outputs=["out"],
            metadata={
                "function": _compact_expr(function_ref), "semantics": "map.v0.1",
                **_named_scalar_map_body(builder, function_ref, current.payload_type),
            },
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
                **_named_scalar_map_body(builder, predicate.strip(), current.payload_type),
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

    if name == "delay":
        initial = _parse_named_literal(args, "init")
        node = builder.add_node("Delay", inputs=["in"], outputs=["out"], metadata={"initial": initial, "semantics": "delay.v1.0"})
        builder.connect(current, node.id, "in")
        return Endpoint(node.id, "out", current.payload_type)

    if name == "scan":
        initial = _parse_named_literal(args, "init")
        function_ref = _parse_named_expression(args, "fn")
        node = builder.add_node("Scan", inputs=["in"], outputs=["out"], metadata={"initial": initial, "function": _compact_expr(function_ref), "semantics": "scan.v1.0"})
        builder.connect(current, node.id, "in")
        return Endpoint(node.id, "out", current.payload_type)

    if name == "feedback":
        initial = _parse_named_literal(args, "init")
        limit = int(_parse_named_literal(args, "limit"))
        if limit <= 0:
            raise LoweringError("feedback limit must be positive")
        function_ref = _parse_named_expression(args, "fn")
        node = builder.add_node("Feedback", inputs=["in"], outputs=["out"], metadata={"initial": initial, "limit": limit, "function": _compact_expr(function_ref), "semantics": "feedback.v1.0"})
        builder.connect(current, node.id, "in")
        return Endpoint(node.id, "out", current.payload_type)

    if name == "iterate":
        count = int(_parse_named_literal(args, "count"))
        if count < 0 or count > 256:
            raise LoweringError("iterate count must be in 0..256")
        function_ref = _parse_named_expression(args, "fn")
        for iteration in range(count):
            node = builder.add_node("Map", inputs=["in"], outputs=["out"], metadata={"function": _compact_expr(function_ref), "semantics": "map.v0.1", "bounded_recursion": True, "iteration": iteration, "iteration_count": count})
            builder.connect(current, node.id, "in")
            current = Endpoint(node.id, "out", current.payload_type)
        return current

    if name in {"reduce", "window"}:
        size = int(_parse_named_literal(args, "size"))
        if size <= 0:
            raise LoweringError(f"{name} size must be positive")
        metadata: dict[str, object] = {"size": size, "semantics": f"{name}.v1.0"}
        if name == "reduce":
            metadata["function"] = _compact_expr(_parse_named_expression(args, "fn"))
        node = builder.add_node(name.title(), inputs=["in"], outputs=["out"], metadata=metadata)
        builder.connect(current, node.id, "in")
        output_type = current.payload_type if name == "reduce" else "(" + ", ".join([current.payload_type] * size) + ")"
        return Endpoint(node.id, "out", output_type)

    if name == "map_effect":
        effect_ref = args[0] if args else "<missing>"
        call_metadata, response_type = _parse_effect_service_call(
            builder,
            effect_ref,
            current.payload_type,
        )
        semantic_versions = [
            "map_effect.v0.6",
            "service_call.v0.6",
            str(call_metadata["semantics"]),
        ]
        if (
            _is_testcpu_builder(builder)
            and call_metadata.get("service_type") == "RegFile"
            and call_metadata.get("method") == "write"
        ):
            semantic_versions.append("testcpu.writeback.v1.9")
            if "mem0" in builder.service_instances:
                semantic_versions.append("testcpu.load_store_writeback.v2.2")
            call_metadata = call_metadata | {
                "demonstrator": "TestCPU",
                "isa": "TestCPU",
                "x0_fixed_zero": True,
            }
            if "mem0" in builder.service_instances:
                call_metadata["memory_service_id"] = "mem0"
        node = builder.add_node(
            "ServiceCall",
            inputs=["in"],
            outputs=["out"],
            metadata={
                "semantics": "counter.inc.v0.6",
                "semantic_versions": semantic_versions,
                "source_operator": "map_effect",
                "effect": _compact_expr(effect_ref),
                "effectful": True,
                "response_type": response_type,
                **call_metadata,
            },
            preferred_id=builder._next_node_id("service_call"),
        )
        builder.connect(current, node.id, "in")
        return Endpoint(node.id, "out", response_type)

    if name == "decode":
        if args:
            raise LoweringError("decode takes no arguments in v0.8")
        return _lower_decode(builder, current)

    if name == "read_operands":
        return _lower_read_operands(builder, current, args)

    if name == "execute_alu":
        if args:
            raise LoweringError("execute_alu takes no arguments in v0.8")
        return _lower_execute_alu(builder, current)

    raise LoweringError(f"unsupported pipeline operator: {name}")


def _parse_named_expression(args: list[str], name: str) -> str:
    for arg in args:
        key, separator, value = arg.partition("=")
        if separator and key.strip() == name:
            return value.strip()
    raise LoweringError(f"missing required {name}= argument")


def _parse_named_literal(args: list[str], name: str) -> object:
    raw = _parse_named_expression(args, name)
    if raw == "true":
        return True
    if raw == "false":
        return False
    try:
        return int(raw, 0)
    except ValueError as exc:
        raise LoweringError(f"{name} must be an integer or boolean literal") from exc


def _lower_decode(builder: GraphBuilder, current: Endpoint) -> Endpoint:
    if current.payload_type != "Instr":
        raise LoweringError(f"decode requires Stream<Instr>, found Stream<{current.payload_type}>")
    metadata: dict[str, object] = {"semantics": "decode.v0.8"}
    if _is_testcpu_builder(builder):
        metadata.update(
            {
                "semantic_versions": ["decode.v0.8", "testcpu.decode.v1.9"],
                "demonstrator": "TestCPU",
                "isa": "TestCPU",
            }
        )
    node = builder.add_node(
        "Decode",
        inputs=["in"],
        outputs=["out"],
        metadata=metadata,
        preferred_id=builder._next_node_id("decode"),
    )
    builder.connect(current, node.id, "in")
    return Endpoint(node.id, "out", "DecodedInstr")


def _lower_read_operands(
    builder: GraphBuilder,
    current: Endpoint,
    args: list[str],
) -> Endpoint:
    if current.payload_type != "DecodedInstr":
        raise LoweringError(
            f"read_operands requires Stream<DecodedInstr>, found Stream<{current.payload_type}>"
        )
    if len(args) != 1:
        raise LoweringError("read_operands expects one RegFile service id")
    service_id = args[0].strip()
    if service_id not in builder.service_instances:
        raise LoweringError(f"read_operands uses undeclared RegFile service {service_id!r}")
    if builder.service_instances[service_id] != "RegFile":
        raise LoweringError("read_operands requires a RegFile service")

    metadata: dict[str, object] = {
        "semantics": "read_operands.v0.8",
        "service_id": service_id,
        "service_type": "RegFile",
        "method": "read_operands",
        "ordering_domain": f"service:{service_id}",
        "architectural_state": True,
    }
    if _is_testcpu_builder(builder):
        metadata.update(
            {
                "semantic_versions": ["read_operands.v0.8", "testcpu.read_operands.v1.9"],
                "demonstrator": "TestCPU",
                "isa": "TestCPU",
                "x0_fixed_zero": True,
            }
        )

    node = builder.add_node(
        "ReadOperands",
        inputs=["in"],
        outputs=["out"],
        metadata=metadata,
        preferred_id=builder._next_node_id("read_operands"),
    )
    builder.connect(current, node.id, "in")
    return Endpoint(node.id, "out", "Operands")


def _lower_execute_alu(builder: GraphBuilder, current: Endpoint) -> Endpoint:
    if current.payload_type != "Operands":
        raise LoweringError(
            f"execute_alu requires Stream<Operands>, found Stream<{current.payload_type}>"
        )
    metadata: dict[str, object] = {"semantics": "execute_alu.v0.8"}
    if _is_testcpu_builder(builder):
        semantic_versions = ["execute_alu.v0.8", "testcpu.execute_alu.v1.9"]
        semantic_versions.append("testcpu.control_flow.v2.3")
        if builder.function.name == "tiny_riscv":
            semantic_versions.append("testcpu.tiny_riscv.v2.5")
        if "mem0" in builder.service_instances:
            semantic_versions.append("testcpu.load_store.v2.2")
        metadata.update(
            {
                "semantic_versions": semantic_versions,
                "demonstrator": "TestCPU",
                "isa": "TestCPU",
            }
        )
        if "mem0" in builder.service_instances:
            metadata["memory_service_id"] = "mem0"
    node = builder.add_node(
        "ExecuteAlu",
        inputs=["in"],
        outputs=["out"],
        metadata=metadata,
        preferred_id=builder._next_node_id("execute_alu"),
    )
    builder.connect(current, node.id, "in")
    return Endpoint(node.id, "out", "ExecResult")


def _named_scalar_map_body(builder: GraphBuilder, name: str, input_type: str) -> dict[str, str]:
    # Follow typed unary forwarding calls without expanding arbitrary source text.
    forwarded = re.fullmatch(r"fn\s+(\w+)\s*=>\s*(\w+)\s*\(\s*\1\s*\)", name.strip())
    name = forwarded[2] if forwarded else name
    seen = set()
    result_type = None
    while name not in seen:
        seen.add(name)
        function = builder.program.functions.get(name)
        if function is None or not function.is_pure or len(function.params) != 1:
            break
        param = function.params[0]
        if param.type != input_type or (result_type is not None and result_type != function.return_type):
            break
        result_type = function.return_type
        expression = _compact_expr(f"fn {param.name} => {function.body}")
        if result_type == input_type and parse_scalar_uint_map(expression, input_type) is not None:
            return {"scalar_body": expression}
        if result_type == "Bool" and parse_scalar_uint_predicate(expression, input_type):
            return {"scalar_body": expression}
        call = parse_call(function.body.strip())
        if not call or call[1] != [param.name]:
            break
        name = call[0]
    return {}


def _infer_map_output(builder: GraphBuilder, function_ref: str, input_type: str) -> str:
    function_ref = function_ref.strip()
    if function_ref in builder.program.functions:
        return builder.program.functions[function_ref].return_type

    lambda_call = re.search(r"=>\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(", function_ref)
    if lambda_call:
        callee = lambda_call.group(1)
        if callee in builder.program.functions:
            return builder.program.functions[callee].return_type

    if parse_scalar_uint_predicate(function_ref, input_type) is not None:
        return "Bool"
    return input_type


def is_effect_type(type_name: str) -> bool:
    return type_name.strip().startswith("Effect<")


def _parse_effect_service_call(
    builder: GraphBuilder,
    effect_ref: str,
    input_type: str,
) -> tuple[dict[str, object], str]:
    match = re.fullmatch(
        r"fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*=>\s*"
        r"([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)",
        effect_ref.strip(),
        re.S,
    )
    if not match:
        raise LoweringError(
            "map_effect supports only fn x => service.method(...) service calls"
        )

    param_name, service_id, method, args_text = match.groups()
    args = split_top_level(args_text, ",", type_arguments=False)
    if service_id not in builder.service_instances:
        raise LoweringError(
            f"service_call uses undeclared service {service_id!r}"
        )
    service_type = builder.service_instances[service_id]

    common: dict[str, object] = {
        "service_id": service_id,
        "service_type": service_type,
        "method": method,
        "ordering_domain": f"service:{service_id}",
        "input_value_state": value_state(input_type),
    }

    if service_type == "Counter" and method == "inc":
        if input_type != "UInt<32>":
            raise LoweringError("counter.inc requires a UInt<32> delta")
        if args != [param_name]:
            raise LoweringError("counter.inc expects exactly the input token as its delta")
        return (
            common
            | {
                "semantics": "counter.inc.v0.6",
                "effect_type": "Effect<UInt<32>>",
                "architectural_state": False,
            },
            "UInt<32>",
        )

    if service_type == "RegFile" and method == "write":
        if len(args) != 2:
            raise LoweringError("regs0.write expects reg_id and value")
        state = value_state(input_type)
        if state == "speculative":
            raise LoweringError(
                "Speculative<T> cannot write architectural state; pass through commit_in_order"
            )
        if state != "committed":
            raise LoweringError(
                "RegFile.write requires Committed<UInt<32>>; pass through commit_in_order"
            )
        inner_type = value_inner_type(input_type)
        metadata_extra: dict[str, object]
        if inner_type == "UInt<32>" and args[1].strip() == param_name:
            metadata_extra = {
                "register_id": _parse_reg_id(args[0]),
                "value_source": "token",
            }
        elif (
            inner_type == "ExecResult"
            and args[0].strip() == f"{param_name}.rd"
            and args[1].strip() == f"{param_name}.value"
        ):
            metadata_extra = {
                "register_id_source": "token.rd",
                "value_source": "token.value",
            }
        else:
            raise LoweringError(
                "RegFile.write requires Committed<UInt<32>> as regs0.write(reg, v) "
                "or Committed<ExecResult> as regs0.write(v.rd, v.value)"
            )
        return (
            common
            | {
                "semantics": "regfile.write.v0.7",
                "effect_type": "Effect<Ack>",
                "architectural_state": True,
                "requires_value_state": "committed",
            }
            | metadata_extra,
            "Ack",
        )

    if service_type == "RegFile" and method == "read":
        if len(args) != 1:
            raise LoweringError("regs0.read expects exactly one reg_id")
        reg_id = _parse_reg_id(args[0])
        return (
            common
            | {
                "semantics": "regfile.read.v0.7",
                "effect_type": "Effect<UInt<32>>",
                "architectural_state": True,
                "register_id": reg_id,
            },
            "UInt<32>",
        )

    if service_type == "MemoryService" and method == "read":
        if len(args) != 1:
            raise LoweringError("mem0.read expects exactly one address")
        address_metadata = _parse_memory_address_arg(args[0], param_name)
        if address_metadata["address_source"] == "token" and input_type != "UInt<32>":
            raise LoweringError("memory address token must be UInt<32>")
        return (
            common
            | {
                "semantics": "memory.read.v2.1",
                "semantic_versions": ["map_effect.v0.6", "service_call.v0.6", "memory.read.v2.1"],
                "effect_type": "Effect<UInt<32>>",
                "architectural_state": True,
                **address_metadata,
            },
            "UInt<32>",
        )

    if service_type == "MemoryService" and method == "write":
        if len(args) != 2:
            raise LoweringError("mem0.write expects address and value")
        state = value_state(input_type)
        if state == "speculative":
            raise LoweringError(
                "Speculative<T> cannot write MemoryService state; pass through commit_in_order"
            )
        if state != "committed":
            raise LoweringError(
                "MemoryService.write requires Committed<UInt<32>>; pass through commit_in_order"
            )
        inner_type = value_inner_type(input_type)
        if inner_type != "UInt<32>" or args[1].strip() != param_name:
            raise LoweringError(
                "MemoryService.write requires Committed<UInt<32>> as mem0.write(addr, value)"
            )
        address_metadata = _parse_memory_address_arg(args[0], param_name)
        if address_metadata.get("address_source") == "token":
            raise LoweringError("MemoryService.write requires a constant aligned address in v2.1")
        return (
            common
            | {
                "semantics": "memory.write.v2.1",
                "semantic_versions": ["map_effect.v0.6", "service_call.v0.6", "memory.write.v2.1"],
                "effect_type": "Effect<Ack>",
                "architectural_state": True,
                "requires_value_state": "committed",
                "value_source": "token",
                **address_metadata,
            },
            "Ack",
        )

    raise LoweringError(f"unsupported service method: {service_type}.{method}")


def _lower_commit_in_order(builder: GraphBuilder, current: Endpoint) -> Endpoint:
    state = value_state(current.payload_type)
    if state == "committed":
        raise LoweringError("commit_in_order cannot be applied to an already Committed<T> stream")
    if state != "speculative":
        raise LoweringError("commit_in_order requires a Speculative<T> stream")

    inner_type = value_inner_type(current.payload_type)
    metadata: dict[str, object] = {
        "semantics": "commit_in_order.v0.7",
        "input_value_state": "speculative",
        "output_value_state": "committed",
        "commit_policy": "in_order",
    }
    if _is_testcpu_builder(builder):
        metadata.update(
            {
                "semantic_versions": [
                    "commit_in_order.v0.7",
                    "testcpu.commit.v1.9",
                    "testcpu.flush_rollback.v2.4",
                ],
                "demonstrator": "TestCPU",
                "isa": "TestCPU",
            }
        )

    node = builder.add_node(
        "Commit",
        inputs=["in"],
        outputs=["out"],
        metadata=metadata,
        preferred_id=builder._next_node_id("commit_in_order"),
    )
    builder.connect(current, node.id, "in")
    return Endpoint(node.id, "out", f"Committed<{inner_type}>")


def value_state(type_name: str) -> str:
    stripped = type_name.strip()
    if stripped.startswith("Speculative<") and stripped.endswith(">"):
        return "speculative"
    if stripped.startswith("Committed<") and stripped.endswith(">"):
        return "committed"
    return "plain"


def _is_testcpu_builder(builder: GraphBuilder) -> bool:
    return builder.function.name in {"testcpu", "tiny_riscv"}


def value_inner_type(type_name: str) -> str:
    stripped = type_name.strip()
    for prefix in ("Speculative<", "Committed<", "Effect<"):
        if stripped.startswith(prefix) and stripped.endswith(">"):
            return stripped[len(prefix) : -1].strip()
    return stripped


def _is_speculative_tag_expr(function_ref: str) -> bool:
    return bool(
        re.fullmatch(
            r"fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*=>\s*speculative\s*\(\s*\1\s*\)",
            function_ref.strip(),
            re.S,
        )
    )


def _parse_reg_id(expr: str) -> int:
    text = expr.strip()
    if not re.fullmatch(r"\d+", text):
        raise LoweringError("RegFile register id must be a constant UInt<5> in v0.7")
    value = int(text)
    if value < 0 or value > 31:
        raise LoweringError("RegFile register id must be in range 0..31")
    return value


def _parse_memory_address_arg(expr: str, param_name: str) -> dict[str, object]:
    text = expr.strip()
    if text == param_name:
        return {"address_source": "token"}
    if not re.fullmatch(r"\d+", text):
        raise LoweringError("MemoryService address must be a UInt<32> token or constant")
    value = int(text)
    _validate_memory_address(value)
    return {"address": value, "address_source": "constant"}


def _validate_memory_address(value: int) -> None:
    if value < 0 or value > 0xFFFFFFFF:
        raise LoweringError("MemoryService address must be in range 0..2^32-1")
    if value % 4 != 0:
        raise LoweringError("MemoryService address must be 4-byte aligned")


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


def _check_effect_safety(program: Program, function: FunctionDef) -> None:
    for candidate in program.functions.values():
        if candidate.is_pure and _contains_service_call(candidate.body):
            raise LoweringError(
                f"function {candidate.name}: service calls are not allowed in pure functions"
            )
    if ".write(" not in function.body:
        return
    for param in function.params:
        if (
            "commit_in_order" not in function.body
            and ("Stream<Speculative<" in param.type or param.type.startswith("Speculative<"))
        ):
            raise LoweringError(
                "Cannot write Speculative<T> to committed architectural state. "
                "Hint: pass the value through commit_in_order before writeback."
            )


def _contains_service_call(text: str) -> bool:
    return bool(re.search(r"\b[A-Za-z_][A-Za-z0-9_]*\s*\.\s*(?:inc|write|read|load|store)\s*\(", text))


def _normalize_body(body: str) -> str:
    text = body.strip()
    if text.endswith(";"):
        text = text[:-1].strip()
    return text


def _split_body_statements(body: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("|>") and current:
            current.append(line)
            continue
        if current:
            statements.append(" ".join(current).rstrip(";").strip())
        current = [line]
    if current:
        statements.append(" ".join(current).rstrip(";").strip())
    return statements


def _is_resource_statement(statement: str) -> bool:
    stripped = statement.strip()
    return stripped.startswith("let ") or _is_drop_statement(stripped)


def _is_drop_statement(statement: str) -> bool:
    call = parse_call(statement.strip())
    return bool(call and call[0] == "drop")


def _compact_expr(expr: str) -> str:
    return " ".join(expr.strip().split())
