from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .diagnostics import TramaError
from .model import Channel, Graph, Node


class SimulationError(TramaError):
    pass


@dataclass
class Token:
    id: int
    value: Any


@dataclass
class ChannelState:
    id: str
    capacity: int
    queue: list[Token] = field(default_factory=list)

    def can_push(self) -> bool:
        return len(self.queue) < self.capacity

    def can_pop(self) -> bool:
        return bool(self.queue)

    def push(self, token: Token) -> None:
        if not self.can_push():
            raise SimulationError(f"channel {self.id} is full")
        self.queue.append(token)

    def pop(self) -> Token:
        if not self.can_pop():
            raise SimulationError(f"channel {self.id} is empty")
        return self.queue.pop(0)


@dataclass
class NodeState:
    id: str
    firing_count: int = 0
    storage: list[Token] = field(default_factory=list)
    merge_next: int = 0


@dataclass
class SimulationState:
    channels: dict[str, ChannelState]
    nodes: dict[str, NodeState]
    input_tokens: dict[str, list[Token]]
    input_offsets: dict[str, int]
    outputs: dict[str, list[Token]]
    next_token_id: int
    step_count: int = 0


@dataclass
class SimulationResult:
    outputs: dict[str, list[Any]]
    consumed_input_counts: dict[str, int]
    produced_output_counts: dict[str, int]
    step_count: int
    quiesced: bool
    stuck: bool
    max_steps_reached: bool
    remaining_channel_queues: dict[str, list[Any]]
    node_firing_counts: dict[str, int]
    messages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "outputs": self.outputs,
            "consumed_input_counts": self.consumed_input_counts,
            "produced_output_counts": self.produced_output_counts,
            "step_count": self.step_count,
            "quiesced": self.quiesced,
            "stuck": self.stuck,
            "max_steps_reached": self.max_steps_reached,
            "remaining_channel_queues": self.remaining_channel_queues,
            "node_firing_counts": self.node_firing_counts,
            "messages": self.messages,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2) + "\n"


FunctionRegistry = dict[str, Callable[..., Any]]


def simulate_tnet(
    graph: Graph,
    inputs: dict[str, list[Any]],
    max_steps: int = 1000,
    functions: FunctionRegistry | None = None,
    predicates: FunctionRegistry | None = None,
) -> SimulationResult:
    state = _initial_state(graph, inputs)
    functions = functions or {}
    predicates = predicates or {}
    messages: list[str] = []
    max_steps_reached = False
    stuck = False

    while state.step_count < max_steps:
        if _is_quiesced(graph, state):
            break

        fired = _fire_one_node(graph, state, functions, predicates)
        if not fired:
            stuck = True
            messages.append("simulation stuck: no node could fire before quiescence")
            break
        state.step_count += 1
        if _is_quiesced(graph, state):
            break
    else:
        max_steps_reached = True
        messages.append("simulation stopped after reaching max_steps")

    quiesced = _is_quiesced(graph, state)
    if quiesced:
        stuck = False

    return SimulationResult(
        outputs={
            node_id: [_jsonable(token.value) for token in tokens]
            for node_id, tokens in sorted(state.outputs.items())
        },
        consumed_input_counts=dict(sorted(state.input_offsets.items())),
        produced_output_counts={
            node_id: len(tokens) for node_id, tokens in sorted(state.outputs.items())
        },
        step_count=state.step_count,
        quiesced=quiesced,
        stuck=stuck,
        max_steps_reached=max_steps_reached,
        remaining_channel_queues={
            channel_id: [_jsonable(token.value) for token in channel.queue]
            for channel_id, channel in sorted(state.channels.items())
        },
        node_firing_counts={
            node_id: node_state.firing_count
            for node_id, node_state in sorted(state.nodes.items())
        },
        messages=messages,
    )


def _initial_state(graph: Graph, inputs: dict[str, list[Any]]) -> SimulationState:
    next_token_id = 0
    input_tokens: dict[str, list[Token]] = {}
    input_offsets: dict[str, int] = {}
    outputs: dict[str, list[Token]] = {}

    for node in graph.nodes:
        if node.kind == "Input":
            raw_values = inputs.get(node.id, [])
            tokens = []
            for value in raw_values:
                tokens.append(Token(next_token_id, copy.deepcopy(value)))
                next_token_id += 1
            input_tokens[node.id] = tokens
            input_offsets[node.id] = 0
        elif node.kind == "Output":
            outputs[node.id] = []

    return SimulationState(
        channels={
            channel.id: ChannelState(channel.id, channel.capacity)
            for channel in graph.channels
        },
        nodes={node.id: NodeState(node.id) for node in graph.nodes},
        input_tokens=input_tokens,
        input_offsets=input_offsets,
        outputs=outputs,
        next_token_id=next_token_id,
    )


def _fire_one_node(
    graph: Graph,
    state: SimulationState,
    functions: FunctionRegistry,
    predicates: FunctionRegistry,
) -> bool:
    for node in graph.nodes:
        fired = _try_fire_node(graph, state, node, functions, predicates)
        if fired:
            state.nodes[node.id].firing_count += 1
            return True
    return False


def _try_fire_node(
    graph: Graph,
    state: SimulationState,
    node: Node,
    functions: FunctionRegistry,
    predicates: FunctionRegistry,
) -> bool:
    if node.kind == "Input":
        return _fire_input(graph, state, node)
    if node.kind == "Output":
        return _fire_output(graph, state, node)
    if node.kind == "Map":
        return _fire_map(graph, state, node, functions)
    if node.kind == "Filter":
        return _fire_filter(graph, state, node, predicates)
    if node.kind == "Buffer":
        return _fire_buffer(graph, state, node)
    if node.kind.startswith("Join"):
        return _fire_join(graph, state, node)
    if node.kind == "Fork":
        return _fire_fork(graph, state, node)
    if node.kind == "Drop":
        return _fire_drop(graph, state, node)
    if node.kind == "Merge":
        return _fire_merge(graph, state, node)
    return False


def _fire_input(graph: Graph, state: SimulationState, node: Node) -> bool:
    offset = state.input_offsets.get(node.id, 0)
    tokens = state.input_tokens.get(node.id, [])
    if offset >= len(tokens):
        return False

    outputs = _output_channels(graph, node)
    if len(outputs) != 1:
        return False
    out = state.channels[outputs[0].id]
    if not out.can_push():
        return False

    out.push(tokens[offset])
    state.input_offsets[node.id] = offset + 1
    return True


def _fire_output(graph: Graph, state: SimulationState, node: Node) -> bool:
    inputs = _input_channels(graph, node)
    if len(inputs) != 1:
        return False
    channel = state.channels[inputs[0].id]
    if not channel.can_pop():
        return False

    state.outputs.setdefault(node.id, []).append(channel.pop())
    return True


def _fire_map(
    graph: Graph,
    state: SimulationState,
    node: Node,
    functions: FunctionRegistry,
) -> bool:
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False
    if not in_channel.can_pop() or not out_channel.can_push():
        return False

    token = in_channel.pop()
    function_ref = str(node.metadata.get("function", ""))
    value = _eval_map(function_ref, token.value, functions)
    out_channel.push(_new_token(state, value))
    return True


def _fire_filter(
    graph: Graph,
    state: SimulationState,
    node: Node,
    predicates: FunctionRegistry,
) -> bool:
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False
    if not in_channel.can_pop():
        return False

    token = in_channel.queue[0]
    predicate_ref = str(node.metadata.get("predicate", ""))
    keep = _eval_predicate(predicate_ref, token.value, predicates)
    if keep and not out_channel.can_push():
        return False

    token = in_channel.pop()
    if keep:
        out_channel.push(token)
    return True


def _fire_buffer(graph: Graph, state: SimulationState, node: Node) -> bool:
    node_state = state.nodes[node.id]
    depth = int(node.metadata.get("depth", 1))
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False

    if node_state.storage and out_channel.can_push():
        out_channel.push(node_state.storage.pop(0))
        return True

    if len(node_state.storage) < depth and in_channel.can_pop():
        node_state.storage.append(in_channel.pop())
        return True

    return False


def _fire_join(graph: Graph, state: SimulationState, node: Node) -> bool:
    input_channels = [_channel_for_target_port(graph, state, node, port) for port in node.inputs]
    outputs = _output_channels(graph, node)
    if any(channel is None for channel in input_channels) or len(outputs) != 1:
        return False
    out_channel = state.channels[outputs[0].id]
    if not out_channel.can_push():
        return False
    if not all(channel.can_pop() for channel in input_channels if channel is not None):
        return False

    values = [channel.pop().value for channel in input_channels if channel is not None]
    out_channel.push(_new_token(state, tuple(values)))
    return True


def _fire_fork(graph: Graph, state: SimulationState, node: Node) -> bool:
    inputs = _input_channels(graph, node)
    outputs = [_channel_for_source_port(graph, state, node, port) for port in node.outputs]
    if len(inputs) != 1 or len(outputs) != 2 or any(channel is None for channel in outputs):
        return False
    in_channel = state.channels[inputs[0].id]
    out0, out1 = outputs
    if not in_channel.can_pop() or not out0.can_push() or not out1.can_push():
        return False

    token = in_channel.pop()
    out0.push(_new_token(state, copy.deepcopy(token.value)))
    out1.push(_new_token(state, copy.deepcopy(token.value)))
    return True


def _fire_drop(graph: Graph, state: SimulationState, node: Node) -> bool:
    inputs = _input_channels(graph, node)
    if len(inputs) != 1:
        return False
    channel = state.channels[inputs[0].id]
    if not channel.can_pop():
        return False
    channel.pop()
    return True


def _fire_merge(graph: Graph, state: SimulationState, node: Node) -> bool:
    input_channels = [_channel_for_target_port(graph, state, node, port) for port in node.inputs]
    outputs = _output_channels(graph, node)
    if len(input_channels) != 2 or any(channel is None for channel in input_channels):
        return False
    if len(outputs) != 1:
        return False
    out_channel = state.channels[outputs[0].id]
    if not out_channel.can_push():
        return False

    choice = _choose_merge_input(node, state.nodes[node.id], input_channels)
    if choice is None:
        return False
    out_channel.push(input_channels[choice].pop())
    return True


def _choose_merge_input(
    node: Node,
    node_state: NodeState,
    input_channels: list[ChannelState],
) -> int | None:
    available = [index for index, channel in enumerate(input_channels) if channel.can_pop()]
    if not available:
        return None

    policy = node.metadata.get("policy")
    if policy == "PriorityLeft":
        return 0 if 0 in available else 1
    if policy == "PriorityRight":
        return 1 if 1 in available else 0
    if policy == "Fair":
        preferred = node_state.merge_next
        other = 1 - preferred
        if preferred in available:
            node_state.merge_next = other
            return preferred
        node_state.merge_next = preferred
        return other if other in available else None
    raise SimulationError(f"unsupported merge policy: {policy}")


def _eval_map(
    function_ref: str,
    value: Any,
    functions: FunctionRegistry,
) -> Any:
    if function_ref in functions:
        return functions[function_ref](value)
    if function_ref == "transform":
        return _builtin_transform(value)
    if function_ref.startswith("fn "):
        return _eval_lambda(function_ref, value, functions)
    return {"symbolic": function_ref, "input": _jsonable(value)}


def _eval_predicate(
    predicate_ref: str,
    value: Any,
    predicates: FunctionRegistry,
) -> bool:
    if predicate_ref in predicates:
        return bool(predicates[predicate_ref](value))
    if predicate_ref == "fn e => classify(e) != Drop":
        return _builtin_classify(value) != "Drop"
    if predicate_ref.startswith("fn "):
        result = _eval_lambda(predicate_ref, value, predicates)
        if isinstance(result, bool):
            return result
    raise SimulationError(f"cannot evaluate filter predicate: {predicate_ref}")


def _eval_lambda(
    lambda_ref: str,
    value: Any,
    functions: FunctionRegistry,
) -> Any:
    match = re.fullmatch(r"fn\s+(.+?)\s*=>\s*(.+)", lambda_ref.strip(), re.S)
    if not match:
        return {"symbolic": lambda_ref, "input": _jsonable(value)}

    params_text, expr = match.groups()
    params = _parse_lambda_params(params_text)
    values = list(value) if isinstance(value, (tuple, list)) else [value]
    env = {param: _to_namespace(values[index]) for index, param in enumerate(params)}

    if "alu(" in expr:
        return _builtin_alu(*[_unwrap(env[param]) for param in params])

    env.update(functions)
    safe_expr = (
        expr.replace("&&", " and ")
        .replace("||", " or ")
        .replace("true", "True")
        .replace("false", "False")
    )
    try:
        return eval(safe_expr, {"__builtins__": {}}, env)
    except Exception:
        return {"symbolic": lambda_ref, "input": _jsonable(value)}


def _parse_lambda_params(params_text: str) -> list[str]:
    text = params_text.strip()
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1]
    return [part.strip() for part in text.split(",") if part.strip()]


def _builtin_transform(value: Any) -> Any:
    if isinstance(value, dict) and {"id", "value", "kind"} <= set(value):
        return {
            "id": value["id"],
            "value": value["value"] * 2,
            "kind": value["kind"],
        }
    return {"symbolic": "transform", "input": _jsonable(value)}


def _builtin_classify(value: Any) -> str:
    if isinstance(value, dict):
        if value.get("kind") == 0:
            return "Drop"
        if value.get("value", 0) > 1000:
            return "Alert"
    return "Normal"


def _builtin_alu(x: int, y: int, op: str) -> int:
    if op == "Add":
        return x + y
    if op == "Sub":
        return x - y
    if op == "And":
        return x & y
    if op == "Or":
        return x | y
    raise SimulationError(f"unsupported ALU op: {op}")


def _new_token(state: SimulationState, value: Any) -> Token:
    token = Token(state.next_token_id, value)
    state.next_token_id += 1
    return token


def _single_in_out(
    graph: Graph,
    state: SimulationState,
    node: Node,
) -> tuple[ChannelState | None, ChannelState | None]:
    inputs = _input_channels(graph, node)
    outputs = _output_channels(graph, node)
    if len(inputs) != 1 or len(outputs) != 1:
        return None, None
    return state.channels[inputs[0].id], state.channels[outputs[0].id]


def _input_channels(graph: Graph, node: Node) -> list[Channel]:
    return [channel for channel in graph.channels if channel.target.node == node.id]


def _output_channels(graph: Graph, node: Node) -> list[Channel]:
    return [channel for channel in graph.channels if channel.source.node == node.id]


def _channel_for_target_port(
    graph: Graph,
    state: SimulationState,
    node: Node,
    port: str,
) -> ChannelState | None:
    for channel in graph.channels:
        if channel.target.node == node.id and channel.target.port == port:
            return state.channels[channel.id]
    return None


def _channel_for_source_port(
    graph: Graph,
    state: SimulationState,
    node: Node,
    port: str,
) -> ChannelState | None:
    for channel in graph.channels:
        if channel.source.node == node.id and channel.source.port == port:
            return state.channels[channel.id]
    return None


def _is_quiesced(graph: Graph, state: SimulationState) -> bool:
    inputs_done = all(
        state.input_offsets.get(node.id, 0) >= len(state.input_tokens.get(node.id, []))
        for node in graph.nodes
        if node.kind == "Input"
    )
    channels_empty = all(not channel.queue for channel in state.channels.values())
    storages_empty = all(not node_state.storage for node_state in state.nodes.values())
    return inputs_done and channels_empty and storages_empty


def _jsonable(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if hasattr(value, "__dict__"):
        return {key: _jsonable(item) for key, item in vars(value).items()}
    return value


class _Namespace:
    def __init__(self, value: Any):
        self._value = value
        if isinstance(value, dict):
            for key, item in value.items():
                setattr(self, key, _to_namespace(item))

    def __eq__(self, other: object) -> bool:
        return self._value == _unwrap(other)

    def __ne__(self, other: object) -> bool:
        return self._value != _unwrap(other)

    def __lt__(self, other: object) -> bool:
        return self._value < _unwrap(other)

    def __le__(self, other: object) -> bool:
        return self._value <= _unwrap(other)

    def __gt__(self, other: object) -> bool:
        return self._value > _unwrap(other)

    def __ge__(self, other: object) -> bool:
        return self._value >= _unwrap(other)

    def __add__(self, other: object) -> Any:
        return self._value + _unwrap(other)

    def __radd__(self, other: object) -> Any:
        return _unwrap(other) + self._value

    def __sub__(self, other: object) -> Any:
        return self._value - _unwrap(other)

    def __rsub__(self, other: object) -> Any:
        return _unwrap(other) - self._value

    def __mul__(self, other: object) -> Any:
        return self._value * _unwrap(other)

    def __rmul__(self, other: object) -> Any:
        return _unwrap(other) * self._value

    def __mod__(self, other: object) -> Any:
        return self._value % _unwrap(other)

    def __and__(self, other: object) -> Any:
        return self._value & _unwrap(other)

    def __or__(self, other: object) -> Any:
        return self._value | _unwrap(other)

    def __repr__(self) -> str:
        return repr(self._value)


def _to_namespace(value: Any) -> Any:
    if isinstance(value, dict):
        return _Namespace(value)
    return value


def _unwrap(value: Any) -> Any:
    if isinstance(value, _Namespace):
        return value._value
    return value
