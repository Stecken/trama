from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .diagnostics import TramaError
from .model import Channel, Graph, Node
from .scalar_uint import parse_scalar_uint_map, parse_scalar_uint_pair_operation, parse_scalar_uint_predicate
from .reference import (
    ReferenceError,
    decode_instruction,
    execute_minipipe_reference,
    execute_operands,
    read_operands as reference_read_operands,
)
from .testcpu_commit import CommitWindow
from .testcpu_reference import (
    CONTROL_FLOW_OPS,
    TestCPUReferenceError,
    decode_testcpu_instruction,
    describe_testcpu_flush,
    execute_testcpu_fixture_state,
    execute_testcpu_operands,
    execute_testcpu_reference,
    execute_testcpu_reference_state,
    read_testcpu_operands,
    testcpu_step_limit,
    write_testcpu_result,
)


class SimulationError(TramaError):
    pass


@dataclass
class Token:
    id: int
    value: Any
    instruction_pc: int | None = None
    instruction_sequence: int | None = None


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
    initialized: bool = False
    accumulator: Any = None


@dataclass
class TestCPUProgram:
    instructions: list[dict[str, Any]]
    max_steps: int
    pc: int = 0
    fetch_pc: int = 0
    commit_window: CommitWindow = field(default_factory=CommitWindow)


@dataclass
class SimulationState:
    channels: dict[str, ChannelState]
    nodes: dict[str, NodeState]
    input_tokens: dict[str, list[Token]]
    input_offsets: dict[str, int]
    outputs: dict[str, list[Token]]
    service_states: dict[str, Any]
    initial_service_states: dict[str, Any]
    service_call_trace: list[dict[str, Any]]
    regfile_call_trace: list[dict[str, Any]]
    memory_call_trace: list[dict[str, Any]]
    memory_read_trace: list[dict[str, Any]]
    memory_write_trace: list[dict[str, Any]]
    writeback_trace: list[dict[str, Any]]
    commit_trace: list[dict[str, Any]]
    instruction_trace: list[dict[str, Any]]
    decoded_trace: list[dict[str, Any]]
    operand_read_trace: list[dict[str, Any]]
    execution_trace: list[dict[str, Any]]
    effective_address_trace: list[dict[str, Any]]
    load_trace: list[dict[str, Any]]
    store_trace: list[dict[str, Any]]
    pc_trace: list[dict[str, Any]]
    branch_decision_trace: list[dict[str, Any]]
    flush_trace: list[dict[str, Any]]
    rollback_trace: list[dict[str, Any]]
    canceled_token_trace: list[dict[str, Any]]
    pipeline_canceled_token_trace: list[dict[str, Any]]
    next_token_id: int
    program: TestCPUProgram | None = None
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
    final_service_state: dict[str, Any] = field(default_factory=dict)
    final_register_state: dict[str, dict[str, int]] = field(default_factory=dict)
    final_memory_state: dict[str, dict[str, int]] = field(default_factory=dict)
    service_call_trace: list[dict[str, Any]] = field(default_factory=list)
    regfile_call_trace: list[dict[str, Any]] = field(default_factory=list)
    memory_call_trace: list[dict[str, Any]] = field(default_factory=list)
    memory_read_trace: list[dict[str, Any]] = field(default_factory=list)
    memory_write_trace: list[dict[str, Any]] = field(default_factory=list)
    writeback_trace: list[dict[str, Any]] = field(default_factory=list)
    commit_trace: list[dict[str, Any]] = field(default_factory=list)
    instruction_trace: list[dict[str, Any]] = field(default_factory=list)
    decoded_trace: list[dict[str, Any]] = field(default_factory=list)
    operand_read_trace: list[dict[str, Any]] = field(default_factory=list)
    execution_trace: list[dict[str, Any]] = field(default_factory=list)
    effective_address_trace: list[dict[str, Any]] = field(default_factory=list)
    load_trace: list[dict[str, Any]] = field(default_factory=list)
    store_trace: list[dict[str, Any]] = field(default_factory=list)
    pc_trace: list[dict[str, Any]] = field(default_factory=list)
    branch_decision_trace: list[dict[str, Any]] = field(default_factory=list)
    flush_trace: list[dict[str, Any]] = field(default_factory=list)
    rollback_trace: list[dict[str, Any]] = field(default_factory=list)
    canceled_token_trace: list[dict[str, Any]] = field(default_factory=list)
    pipeline_canceled_token_trace: list[dict[str, Any]] = field(default_factory=list)
    architectural_state_safety: dict[str, Any] = field(default_factory=dict)
    final_pc: int | None = None
    reference_final_pc: int | None = None
    pc_reference_match: bool | None = None
    reference_final_register_state: dict[str, dict[str, int]] = field(default_factory=dict)
    reference_final_memory_state: dict[str, dict[str, int]] = field(default_factory=dict)
    memory_reference_match: bool | None = None
    reference_match: bool | None = None
    trace: list[dict[str, Any]] = field(default_factory=list)
    invariant_violations: list[str] = field(default_factory=list)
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
            "final_service_state": self.final_service_state,
            "final_register_state": self.final_register_state,
            "final_memory_state": self.final_memory_state,
            "service_call_trace": self.service_call_trace,
            "regfile_call_trace": self.regfile_call_trace,
            "memory_call_trace": self.memory_call_trace,
            "memory_read_trace": self.memory_read_trace,
            "memory_write_trace": self.memory_write_trace,
            "writeback_trace": self.writeback_trace,
            "commit_trace": self.commit_trace,
            "instruction_trace": self.instruction_trace,
            "decoded_trace": self.decoded_trace,
            "operand_read_trace": self.operand_read_trace,
            "execution_trace": self.execution_trace,
            "effective_address_trace": self.effective_address_trace,
            "load_trace": self.load_trace,
            "store_trace": self.store_trace,
            "pc_trace": self.pc_trace,
            "branch_decision_trace": self.branch_decision_trace,
            "flush_trace": self.flush_trace,
            "rollback_trace": self.rollback_trace,
            "canceled_token_trace": self.canceled_token_trace,
            "pipeline_canceled_token_trace": self.pipeline_canceled_token_trace,
            "architectural_state_safety": self.architectural_state_safety,
            "final_pc": self.final_pc,
            "reference_final_pc": self.reference_final_pc,
            "pc_reference_match": self.pc_reference_match,
            "reference_final_register_state": self.reference_final_register_state,
            "reference_final_memory_state": self.reference_final_memory_state,
            "memory_reference_match": self.memory_reference_match,
            "reference_match": self.reference_match,
            "trace": self.trace,
            "invariant_violations": self.invariant_violations,
            "messages": self.messages,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2) + "\n"


FunctionRegistry = dict[str, Callable[..., Any]]


def simulate_tnet(
    graph: Graph,
    inputs: dict[str, Any],
    max_steps: int = 1000,
    functions: FunctionRegistry | None = None,
    predicates: FunctionRegistry | None = None,
    trace: bool = False,
) -> SimulationResult:
    _check_static_simulator_invariants(graph)
    state = _initial_state(graph, inputs)
    functions = functions or {}
    predicates = predicates or {}
    messages: list[str] = []
    trace_entries: list[dict[str, Any]] = []
    invariant_violations: list[str] = []
    max_steps_reached = False
    stuck = False

    while state.step_count < max_steps:
        if _is_quiesced(graph, state):
            break

        fired, trace_entry = _fire_one_node(
            graph,
            state,
            functions,
            predicates,
            step=state.step_count + 1,
            trace_enabled=trace,
        )
        if not fired:
            stuck = True
            messages.append("simulation stuck: no node could fire before quiescence")
            break
        state.step_count += 1
        if trace and trace_entry is not None:
            trace_entries.append(trace_entry)
        if _is_quiesced(graph, state):
            break
    else:
        max_steps_reached = True
        messages.append("simulation stopped after reaching max_steps")

    quiesced = _is_quiesced(graph, state)
    if quiesced:
        stuck = False
    final_register_state = _final_register_state(state)
    final_memory_state = _final_memory_state(state)
    reference_final_pc = None
    if state.program is None:
        reference_final_register_state = _reference_final_register_state(graph, state)
        reference_final_memory_state = _reference_final_memory_state(graph, state)
        reference_pc_trace = []
    else:
        try:
            reference = execute_testcpu_fixture_state(inputs)
        except TestCPUReferenceError as exc:
            raise SimulationError(str(exc)) from exc
        reference_final_register_state = {"regs0": reference["registers"]}
        reference_final_memory_state = {"mem0": reference["memory"]} if "mem0" in final_memory_state else {}
        reference_final_pc = reference["final_pc"]
        reference_pc_trace = reference["pc_trace"]
    reference_match = None
    memory_reference_match = None
    pc_reference_match = None
    architectural_state_safety = _architectural_state_safety(state)
    if reference_final_register_state:
        reference_match = final_register_state == reference_final_register_state
    if reference_final_memory_state:
        memory_reference_match = final_memory_state == reference_final_memory_state
        reference_match = (reference_match is not False) and memory_reference_match
    if state.program is not None:
        pc_reference_match = (
            quiesced
            and state.program.pc == reference_final_pc
            and state.pc_trace == reference_pc_trace
        )
        reference_match = (reference_match is not False) and pc_reference_match
    if not architectural_state_safety.get("arch_state_only_changes_after_commit", True):
        reference_match = False
    if architectural_state_safety.get("canceled_token_commits", 0):
        reference_match = False
    if architectural_state_safety.get("committed_rollbacks", 0):
        reference_match = False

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
        final_service_state=dict(sorted(state.service_states.items())),
        final_register_state=final_register_state,
        final_memory_state=final_memory_state,
        service_call_trace=state.service_call_trace,
        regfile_call_trace=state.regfile_call_trace,
        memory_call_trace=state.memory_call_trace,
        memory_read_trace=state.memory_read_trace,
        memory_write_trace=state.memory_write_trace,
        writeback_trace=state.writeback_trace,
        commit_trace=state.commit_trace,
        instruction_trace=state.instruction_trace,
        decoded_trace=state.decoded_trace,
        operand_read_trace=state.operand_read_trace,
        execution_trace=state.execution_trace,
        effective_address_trace=state.effective_address_trace,
        load_trace=state.load_trace,
        store_trace=state.store_trace,
        pc_trace=state.pc_trace,
        branch_decision_trace=state.branch_decision_trace,
        flush_trace=state.flush_trace,
        rollback_trace=state.rollback_trace,
        canceled_token_trace=state.canceled_token_trace,
        pipeline_canceled_token_trace=state.pipeline_canceled_token_trace,
        architectural_state_safety=architectural_state_safety,
        final_pc=state.program.pc if state.program is not None else None,
        reference_final_pc=reference_final_pc,
        pc_reference_match=pc_reference_match,
        reference_final_register_state=reference_final_register_state,
        reference_final_memory_state=reference_final_memory_state,
        memory_reference_match=memory_reference_match,
        reference_match=reference_match,
        trace=trace_entries,
        invariant_violations=invariant_violations,
        messages=messages,
    )


def _initial_state(graph: Graph, inputs: dict[str, Any]) -> SimulationState:
    next_token_id = 0
    input_tokens: dict[str, list[Token]] = {}
    input_offsets: dict[str, int] = {}
    outputs: dict[str, list[Token]] = {}
    fixture_services = inputs.get("services", {})
    service_states: dict[str, Any] = {}
    instructions = inputs.get("instrs")
    program = None
    if _is_testcpu_graph(graph) and isinstance(instructions, list):
        try:
            program = TestCPUProgram(copy.deepcopy(instructions), testcpu_step_limit(inputs.get("max_steps"), len(instructions)))
        except TestCPUReferenceError as exc:
            raise SimulationError(str(exc)) from exc

    for node in graph.nodes:
        if node.kind == "Input":
            raw_values = inputs.get(node.id, [])
            if program is not None and node.id == "instrs":
                raw_values = []
            tokens = []
            for value in raw_values:
                tokens.append(Token(next_token_id, copy.deepcopy(value)))
                next_token_id += 1
            input_tokens[node.id] = tokens
            input_offsets[node.id] = 0
        elif node.kind == "Output":
            outputs[node.id] = []

    if isinstance(fixture_services, dict):
        for service_id, service_type in graph.service_instances.items():
            raw_config = fixture_services.get(service_id, {})
            if service_type == "RegFile":
                registers = {}
                if isinstance(raw_config, dict):
                    raw_registers = raw_config.get("registers", {})
                    if isinstance(raw_registers, dict):
                        registers = {
                            str(reg_id): int(value)
                            for reg_id, value in raw_registers.items()
                        }
                if _is_testcpu_graph(graph):
                    registers["0"] = 0
                service_states[service_id] = {"type": "RegFile", "registers": registers}
            elif service_type == "MemoryService":
                memory = {}
                if isinstance(raw_config, dict):
                    raw_memory = raw_config.get("memory", raw_config.get("words", {}))
                    if isinstance(raw_memory, dict):
                        memory = _normalize_memory_fixture(raw_memory)
                service_states[service_id] = {"type": "MemoryService", "memory": memory}
            else:
                initial = 0
                if isinstance(raw_config, dict):
                    initial = int(raw_config.get("initial", 0))
                service_states[service_id] = initial & 0xFFFFFFFF if service_type == "Counter" else initial
    else:
        for service_id, service_type in graph.service_instances.items():
            if service_type == "RegFile":
                registers = {"0": 0} if _is_testcpu_graph(graph) else {}
                service_states[service_id] = {"type": "RegFile", "registers": registers}
            elif service_type == "MemoryService":
                service_states[service_id] = {"type": "MemoryService", "memory": {}}
            else:
                service_states[service_id] = 0

    return SimulationState(
        channels={
            channel.id: ChannelState(channel.id, channel.capacity)
            for channel in graph.channels
        },
        nodes={node.id: NodeState(node.id) for node in graph.nodes},
        input_tokens=input_tokens,
        input_offsets=input_offsets,
        outputs=outputs,
        service_states=service_states,
        initial_service_states=copy.deepcopy(service_states),
        service_call_trace=[],
        regfile_call_trace=[],
        memory_call_trace=[],
        memory_read_trace=[],
        memory_write_trace=[],
        writeback_trace=[],
        commit_trace=[],
        instruction_trace=[],
        decoded_trace=[],
        operand_read_trace=[],
        execution_trace=[],
        effective_address_trace=[],
        load_trace=[],
        store_trace=[],
        pc_trace=[],
        branch_decision_trace=[],
        flush_trace=[],
        rollback_trace=[],
        canceled_token_trace=[],
        pipeline_canceled_token_trace=[],
        next_token_id=next_token_id,
        program=program,
    )


def _fire_one_node(
    graph: Graph,
    state: SimulationState,
    functions: FunctionRegistry,
    predicates: FunctionRegistry,
    step: int,
    trace_enabled: bool,
) -> tuple[bool, dict[str, Any] | None]:
    for node in graph.nodes:
        before = _snapshot_node_state(graph, state, node)
        fired = _try_fire_node(graph, state, node, functions, predicates)
        if fired:
            after = _snapshot_node_state(graph, state, node)
            _check_dynamic_simulator_invariants(node, before, after)
            if node.kind == "ServiceCall":
                state.service_call_trace.append(
                    _make_service_call_entry(node, before, after, step)
                )
                if node.metadata.get("service_type") == "RegFile":
                    entry = _make_regfile_call_entry(node, before, after, step)
                    state.regfile_call_trace.append(entry)
                    if node.metadata.get("method") == "write":
                        state.writeback_trace.append(entry)
                        if state.program is not None and "fetch_id" in entry:
                            consumed = _consumed_tokens(before, after)[0]["value"]
                            _retire_testcpu_instruction(state, consumed["value"], step)
                if node.metadata.get("service_type") == "MemoryService":
                    entry = _make_memory_call_entry(node, before, after, step)
                    state.memory_call_trace.append(entry)
                    if node.metadata.get("method") == "read":
                        state.memory_read_trace.append(entry)
                    if node.metadata.get("method") == "write":
                        state.memory_write_trace.append(entry)
            if node.kind == "Commit":
                state.commit_trace.append(_make_commit_entry(node, before, after, step))
            if node.kind == "Decode":
                state.instruction_trace.append(_make_instruction_entry(node, before, after, step))
                state.decoded_trace.append(_make_decoded_entry(node, before, after, step))
            if node.kind == "ReadOperands":
                state.operand_read_trace.append(_make_operand_read_entry(node, before, after, step))
            if node.kind == "ExecuteAlu":
                execution_entry = _make_execution_entry(node, before, after, step)
                state.execution_trace.append(execution_entry)
                if execution_entry.get("effective_address") is not None:
                    state.effective_address_trace.append(execution_entry)
                if execution_entry.get("op") == "Load":
                    state.load_trace.append(execution_entry)
                    memory_entry = _make_testcpu_memory_read_entry(node, before, after, step)
                    state.memory_call_trace.append(memory_entry)
                    state.memory_read_trace.append(memory_entry)
                if execution_entry.get("op") == "Store":
                    state.store_trace.append(execution_entry)
            if (
                node.kind == "ServiceCall"
                and node.metadata.get("service_type") == "RegFile"
                and node.metadata.get("method") == "write"
            ):
                memory_entry = _make_testcpu_memory_writeback_entry(node, before, after, step)
                if memory_entry is not None:
                    state.memory_call_trace.append(memory_entry)
                    state.memory_write_trace.append(memory_entry)
            state.nodes[node.id].firing_count += 1
            trace_entry = _make_trace_entry(node, before, after, step) if trace_enabled else None
            return True, trace_entry
    return False, None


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
    if node.kind == "Decode":
        return _fire_decode(graph, state, node)
    if node.kind == "ReadOperands":
        return _fire_read_operands(graph, state, node)
    if node.kind == "ExecuteAlu":
        return _fire_execute_alu(graph, state, node)
    if node.kind == "SpeculativeTag":
        return _fire_speculative_tag(graph, state, node)
    if node.kind == "Commit":
        return _fire_commit(graph, state, node)
    if node.kind == "Filter":
        return _fire_filter(graph, state, node, predicates)
    if node.kind == "Buffer":
        return _fire_buffer(graph, state, node)
    if node.kind == "Delay":
        return _fire_delay(graph, state, node)
    if node.kind in {"Scan", "Feedback"}:
        return _fire_scan(graph, state, node, functions)
    if node.kind in {"Reduce", "Window"}:
        return _fire_collect(graph, state, node, functions)
    if node.kind == "Route":
        return _fire_route(graph, state, node, predicates)
    if node.kind.startswith("Join"):
        return _fire_join(graph, state, node)
    if node.kind == "Fork":
        return _fire_fork(graph, state, node)
    if node.kind == "Drop":
        return _fire_drop(graph, state, node)
    if node.kind == "Merge":
        return _fire_merge(graph, state, node)
    if node.kind == "ServiceCall":
        return _fire_service_call(graph, state, node)
    return False


def _fire_input(graph: Graph, state: SimulationState, node: Node) -> bool:
    outputs = _output_channels(graph, node)
    if len(outputs) != 1:
        return False
    out = state.channels[outputs[0].id]
    if not out.can_push():
        return False

    program = state.program
    if program is not None and node.id == "instrs":
        if program.fetch_pc >= len(program.instructions):
            return False
        next_window = program.commit_window.fetch(state.next_token_id)
        if next_window is None:
            return False
        out.push(_new_token(
            state,
            copy.deepcopy(program.instructions[program.fetch_pc]),
            instruction_pc=program.fetch_pc,
            instruction_sequence=len(state.pc_trace) + program.commit_window.occupancy,
        ))
        program.commit_window = next_window
        program.fetch_pc += 1
        return True

    offset = state.input_offsets.get(node.id, 0)
    tokens = state.input_tokens.get(node.id, [])
    if offset >= len(tokens):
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


def _fire_decode(graph: Graph, state: SimulationState, node: Node) -> bool:
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False
    if not in_channel.can_pop() or not out_channel.can_push():
        return False

    token = in_channel.queue[0]
    if state.program is not None and token.instruction_sequence is not None:
        if token.id != state.program.commit_window.head:
            return False
        if token.instruction_sequence >= state.program.max_steps:
            raise SimulationError(f"max_steps reached before TestCPU program termination: {state.program.max_steps}")
    in_channel.pop()
    try:
        if node.metadata.get("isa") == "TestCPU":
            decoded = decode_testcpu_instruction(token.value)
        else:
            decoded = decode_instruction(token.value)
    except (ReferenceError, TestCPUReferenceError) as exc:
        raise SimulationError(str(exc)) from exc
    if isinstance(token.value, dict) and token.value.get("canceled"):
        decoded["canceled"] = True
        decoded["cancel_reason"] = token.value.get("cancel_reason", "input token was marked canceled")
    decoded["seq"] = token.id
    if token.instruction_sequence is not None:
        decoded.update(seq=token.instruction_sequence, pc=token.instruction_pc, fetch_id=token.id)
    decoded["instr"] = copy.deepcopy(token.value)
    out_channel.push(_new_token(state, decoded))
    return True


def _fire_read_operands(graph: Graph, state: SimulationState, node: Node) -> bool:
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False
    if not in_channel.can_pop() or not out_channel.can_push():
        return False

    decoded = in_channel.queue[0].value
    if not isinstance(decoded, dict) or "seq" not in decoded:
        raise SimulationError(f"malformed decoded instruction: {decoded!r}")

    service_id = str(node.metadata.get("service_id", ""))
    prior_writes = _regfile_write_count(state, service_id)
    if prior_writes < int(decoded["seq"]):
        return False

    in_channel.pop()
    registers = _regfile_registers(state, service_id)
    if node.metadata.get("isa") == "TestCPU":
        operands = read_testcpu_operands(decoded, registers)
    else:
        operands = reference_read_operands(decoded, registers)
    out_channel.push(_new_token(state, operands))
    return True


def _fire_execute_alu(graph: Graph, state: SimulationState, node: Node) -> bool:
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False
    if not in_channel.can_pop() or not out_channel.can_push():
        return False

    token = in_channel.pop()
    try:
        if node.metadata.get("isa") == "TestCPU":
            memory = _memory_words(state, "mem0") if "mem0" in state.service_states else None
            result = execute_testcpu_operands(token.value, memory)
        else:
            result = execute_operands(token.value)
    except (ReferenceError, TestCPUReferenceError) as exc:
        raise SimulationError(str(exc)) from exc
    result["seq"] = token.value.get("seq")
    result["op"] = token.value.get("op")
    if "fetch_id" in token.value:
        result.update(pc=token.value["pc"], fetch_id=token.value["fetch_id"])
        if result["op"] in CONTROL_FLOW_OPS:
            lhs = token.value.get("rs1_value")
            rhs = token.value.get("rs2_value")
            op = result["op"]
            result["branch"] = {
                "target": result["target"],
                "taken": op == "Jump" or (op == "Beq" and lhs == rhs) or (op == "Bne" and lhs != rhs),
                "rs1": token.value.get("rs1"),
                "rs2": token.value.get("rs2"),
                "rs1_value": lhs,
                "rs2_value": rhs,
            }
    if isinstance(token.value, dict) and token.value.get("canceled"):
        result["canceled"] = True
        result["cancel_reason"] = token.value.get("cancel_reason", "decoded token was marked canceled")
    out_channel.push(_new_token(state, result))
    return True


def _fire_map(
    graph: Graph,
    state: SimulationState,
    node: Node,
    functions: FunctionRegistry,
) -> bool:
    inputs = _input_channels(graph, node)
    outputs = _output_channels(graph, node)
    if len(inputs) != 1 or len(outputs) != 1:
        return False
    incoming, outgoing = inputs[0], outputs[0]
    in_channel, out_channel = state.channels[incoming.id], state.channels[outgoing.id]
    if not in_channel.can_pop() or not out_channel.can_push():
        return False

    token = in_channel.pop()
    function_ref = str(node.metadata.get("function", ""))
    if function_ref not in functions and "scalar_body" in node.metadata:
        function_ref = str(node.metadata["scalar_body"])
    operation = None
    if incoming.payload_type == outgoing.payload_type and function_ref not in functions and type(token.value) is int:
        operation = parse_scalar_uint_map(function_ref, incoming.payload_type)
    elif outgoing.payload_type == "Bool" and function_ref not in functions and type(token.value) is int:
        operation = parse_scalar_uint_predicate(function_ref, incoming.payload_type)
    value = operation.map_value(token.value) if operation is not None else _eval_map(function_ref, token.value, functions)
    out_channel.push(_new_token(state, value))
    return True


def _fire_speculative_tag(graph: Graph, state: SimulationState, node: Node) -> bool:
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False
    if not in_channel.can_pop() or not out_channel.can_push():
        return False

    token = in_channel.pop()
    out_channel.push(_new_token(state, {"state": "speculative", "value": token.value}))
    return True


def _fire_commit(graph: Graph, state: SimulationState, node: Node) -> bool:
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False
    if not in_channel.can_pop() or not out_channel.can_push():
        return False

    token = in_channel.pop()
    value = _unwrap_tagged_value(token.value, "speculative")
    if _is_canceled_value(value):
        raise SimulationError("canceled speculative value cannot commit")
    if state.program is not None:
        program = state.program
        if not isinstance(value, dict) or value.get("pc") != program.pc or value.get("seq") != len(state.pc_trace):
            raise SimulationError("TestCPU instruction reached commit out of program order")
        next_window = program.commit_window.commit(value.get("fetch_id", -1))
        if next_window is None:
            raise SimulationError("TestCPU commit requires the oldest live fetch ID")
        program.commit_window = next_window
    out_channel.push(_new_token(state, {"state": "committed", "value": value}))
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
    keep = _eval_predicate(node, token.value, predicates, _input_channels(graph, node)[0].payload_type)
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


def _fire_delay(graph: Graph, state: SimulationState, node: Node) -> bool:
    node_state = state.nodes[node.id]
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None or not out_channel.can_push():
        return False
    if not node_state.initialized:
        out_channel.push(_new_token(state, copy.deepcopy(node.metadata.get("initial"))))
        node_state.initialized = True
        return True
    if not in_channel.can_pop():
        return False
    out_channel.push(in_channel.pop())
    return True


def _fire_scan(graph: Graph, state: SimulationState, node: Node, functions: FunctionRegistry) -> bool:
    node_state = state.nodes[node.id]
    inputs, outputs = _input_channels(graph, node), _output_channels(graph, node)
    if len(inputs) != 1 or len(outputs) != 1:
        return False
    incoming, outgoing = inputs[0], outputs[0]
    in_channel, out_channel = state.channels[incoming.id], state.channels[outgoing.id]
    if not in_channel.can_pop() or not out_channel.can_push():
        return False
    if node.kind == "Feedback" and state.nodes[node.id].firing_count >= int(node.metadata.get("limit", 0)):
        return False
    if not node_state.initialized:
        node_state.accumulator = copy.deepcopy(node.metadata.get("initial"))
        node_state.initialized = True
    token = in_channel.pop()
    function = str(node.metadata.get("function"))
    operation = None
    if incoming.payload_type == outgoing.payload_type:
        operation = parse_scalar_uint_pair_operation(function, incoming.payload_type)
    accumulator = node_state.accumulator
    if operation is not None and type(accumulator) is int and type(token.value) is int:
        node_state.accumulator = operation.apply(accumulator, token.value)
    else:
        node_state.accumulator = _eval_lambda(function, (accumulator, token.value), functions)
    out_channel.push(_new_token(state, copy.deepcopy(node_state.accumulator)))
    return True


def _fire_collect(graph: Graph, state: SimulationState, node: Node, functions: FunctionRegistry) -> bool:
    node_state = state.nodes[node.id]
    inputs, outputs = _input_channels(graph, node), _output_channels(graph, node)
    if len(inputs) != 1 or len(outputs) != 1:
        return False
    incoming, outgoing = inputs[0], outputs[0]
    in_channel, out_channel = state.channels[incoming.id], state.channels[outgoing.id]
    size = int(node.metadata.get("size", 0))
    if len(node_state.storage) == size and out_channel.can_push():
        values = [token.value for token in node_state.storage]
        if node.kind == "Window":
            result: Any = tuple(values)
        else:
            function = str(node.metadata.get("function"))
            operation = None
            if incoming.payload_type == outgoing.payload_type:
                operation = parse_scalar_uint_pair_operation(function, incoming.payload_type)
            result = values[0]
            for value in values[1:]:
                if operation is not None and type(result) is int and type(value) is int:
                    result = operation.apply(result, value)
                else:
                    result = _eval_lambda(function, (result, value), functions)
        node_state.storage.clear()
        out_channel.push(_new_token(state, result))
        return True
    if len(node_state.storage) < size and in_channel.can_pop():
        node_state.storage.append(in_channel.pop())
        return True
    return False


def _fire_route(graph: Graph, state: SimulationState, node: Node, predicates: FunctionRegistry) -> bool:
    inputs = _input_channels(graph, node)
    if len(inputs) != 1:
        return False
    in_channel = state.channels[inputs[0].id]
    if not in_channel.can_pop():
        return False
    token = in_channel.queue[0]
    port = "true" if _eval_predicate(node, token.value, predicates, inputs[0].payload_type) else "false"
    output = _channel_for_source_port(graph, state, node, port)
    if output is None or not output.can_push():
        return False
    output.push(in_channel.pop())
    return True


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


def _fire_service_call(graph: Graph, state: SimulationState, node: Node) -> bool:
    in_channel, out_channel = _single_in_out(graph, state, node)
    if in_channel is None or out_channel is None:
        return False
    if not in_channel.can_pop() or not out_channel.can_push():
        return False

    service_id = str(node.metadata.get("service_id", ""))
    method = str(node.metadata.get("method", ""))
    service_type = str(node.metadata.get("service_type", ""))
    if not service_id or service_id not in state.service_states:
        raise SimulationError(f"service_call {node.id} has undeclared service_id {service_id!r}")
    token = in_channel.pop()
    if (service_type, method) == ("Counter", "inc"):
        delta = int(token.value)
        updated = (int(state.service_states[service_id]) + delta) & 0xFFFFFFFF
        state.service_states[service_id] = updated
        out_channel.push(_new_token(state, updated))
        return True

    if (service_type, method) == ("RegFile", "write"):
        committed = _unwrap_tagged_value(token.value, "committed")
        if _is_canceled_value(committed):
            raise SimulationError("canceled committed value cannot write architectural state")
        if node.metadata.get("register_id_source") == "token.rd":
            if not isinstance(committed, dict):
                raise SimulationError("RegFile.write expected committed ExecResult")
            if state.program is not None and state.program.commit_window.retire(committed.get("fetch_id", -1), False) is None:
                raise SimulationError("TestCPU writeback requires the committed fetch ID")
            if committed.get("op") == "Store":
                if "mem0" not in state.service_states:
                    raise SimulationError("TestCPU Store requires mem0 MemoryService")
                address = _validate_testcpu_result_address(committed)
                value = int(committed.get("store_value", committed.get("value", 0))) & 0xFFFFFFFF
                _memory_words(state, "mem0")[str(address)] = value
                out_channel.push(_new_token(state, "Ack"))
                return True
            if node.metadata.get("x0_fixed_zero"):
                write_testcpu_result(_regfile_registers(state, service_id), committed)
                out_channel.push(_new_token(state, "Ack"))
                return True
            reg_id = str(int(committed["rd"]))
            value = int(committed["value"])
        else:
            reg_id = str(node.metadata.get("register_id"))
            value = int(committed)
        registers = _regfile_registers(state, service_id)
        if node.metadata.get("x0_fixed_zero") and reg_id == "0":
            registers["0"] = 0
        else:
            registers[reg_id] = value
            if node.metadata.get("x0_fixed_zero"):
                registers["0"] = 0
        out_channel.push(_new_token(state, "Ack"))
        return True

    if (service_type, method) == ("RegFile", "read"):
        reg_id = str(node.metadata.get("register_id"))
        registers = _regfile_registers(state, service_id)
        out_channel.push(_new_token(state, int(registers.get(reg_id, 0))))
        return True

    if (service_type, method) == ("MemoryService", "read"):
        address = _memory_address_from_node(node, token.value)
        memory = _memory_words(state, service_id)
        out_channel.push(_new_token(state, int(memory.get(str(address), 0))))
        return True

    if (service_type, method) == ("MemoryService", "write"):
        committed = _unwrap_tagged_value(token.value, "committed")
        if _is_canceled_value(committed):
            raise SimulationError("canceled committed value cannot write architectural state")
        address = _memory_address_from_node(node, committed)
        try:
            value = int(committed)
        except (TypeError, ValueError) as exc:
            raise SimulationError("MemoryService.write expected committed UInt<32> value") from exc
        memory = _memory_words(state, service_id)
        memory[str(address)] = value & 0xFFFFFFFF
        out_channel.push(_new_token(state, "Ack"))
        return True

    raise SimulationError(f"unsupported service call: {service_type}.{method}")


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
    node: Node,
    value: Any,
    predicates: FunctionRegistry,
    payload_type: str,
) -> bool:
    predicate_ref = str(node.metadata.get("predicate", ""))
    if predicate_ref in predicates:
        return bool(predicates[predicate_ref](value))
    predicate_ref = str(node.metadata.get("scalar_body", predicate_ref))
    operation = parse_scalar_uint_predicate(predicate_ref, payload_type)
    if operation is not None and type(value) is int:
        return operation.map_value(value)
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


def _new_token(
    state: SimulationState,
    value: Any,
    instruction_pc: int | None = None,
    instruction_sequence: int | None = None,
) -> Token:
    token = Token(state.next_token_id, value, instruction_pc, instruction_sequence)
    state.next_token_id += 1
    return token


def _unwrap_tagged_value(value: Any, expected_state: str) -> Any:
    if not isinstance(value, dict) or value.get("state") != expected_state:
        raise SimulationError(f"expected {expected_state} value, found {value!r}")
    return value.get("value")


def _is_canceled_value(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    if value.get("state") == "canceled" or bool(value.get("canceled")):
        return True
    if "value" in value:
        return _is_canceled_value(value.get("value"))
    return False


def _regfile_registers(state: SimulationState, service_id: str) -> dict[str, int]:
    service_state = state.service_states.get(service_id)
    if not isinstance(service_state, dict):
        raise SimulationError(f"service {service_id} is not a RegFile state")
    registers = service_state.setdefault("registers", {})
    if not isinstance(registers, dict):
        raise SimulationError(f"service {service_id} has malformed register state")
    return registers


def _memory_words(state: SimulationState, service_id: str) -> dict[str, int]:
    service_state = state.service_states.get(service_id)
    if not isinstance(service_state, dict):
        raise SimulationError(f"service {service_id} is not a MemoryService state")
    memory = service_state.setdefault("memory", {})
    if not isinstance(memory, dict):
        raise SimulationError(f"service {service_id} has malformed memory state")
    return memory


def _memory_address_from_node(node: Node, token_value: Any) -> int:
    if node.metadata.get("address_source") == "token":
        raw_value = token_value
        if isinstance(raw_value, dict) and "value" in raw_value:
            raw_value = raw_value["value"]
        try:
            address = int(raw_value)
        except (TypeError, ValueError) as exc:
            raise SimulationError("MemoryService address token must be UInt<32>") from exc
    else:
        try:
            address = int(node.metadata.get("address"))
        except (TypeError, ValueError) as exc:
            raise SimulationError("MemoryService call has no concrete address") from exc
    _validate_memory_address(address)
    return address


def _validate_testcpu_result_address(result: dict[str, Any]) -> int:
    try:
        address = int(result.get("address"))
    except (TypeError, ValueError) as exc:
        raise SimulationError("TestCPU memory result has no valid effective address") from exc
    _validate_memory_address(address)
    return address


def _validate_memory_address(address: int) -> None:
    if address < 0 or address > 0xFFFFFFFF:
        raise SimulationError("MemoryService address must be in range 0..2^32-1")
    if address % 4 != 0:
        raise SimulationError("MemoryService address must be 4-byte aligned")


def _normalize_memory_fixture(raw_memory: dict[Any, Any]) -> dict[str, int]:
    normalized: dict[str, int] = {}
    for raw_address, raw_value in raw_memory.items():
        try:
            address = int(raw_address)
        except (TypeError, ValueError) as exc:
            raise SimulationError("MemoryService fixture addresses must be UInt<32> values") from exc
        _validate_memory_address(address)
        normalized[str(address)] = int(raw_value) & 0xFFFFFFFF
    return normalized


def _regfile_write_count(state: SimulationState, service_id: str) -> int:
    return sum(
        1
        for entry in state.regfile_call_trace
        if entry.get("service_id") == service_id and entry.get("method") == "write"
    )


def _final_register_state(state: SimulationState) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for service_id, service_state in state.service_states.items():
        if isinstance(service_state, dict) and service_state.get("type") == "RegFile":
            registers = service_state.get("registers", {})
            if isinstance(registers, dict):
                result[service_id] = {
                    str(reg_id): int(value)
                    for reg_id, value in sorted(registers.items(), key=lambda item: int(item[0]))
                }
    return result


def _final_memory_state(state: SimulationState) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for service_id, service_state in state.service_states.items():
        if isinstance(service_state, dict) and service_state.get("type") == "MemoryService":
            memory = service_state.get("memory", {})
            if isinstance(memory, dict):
                result[service_id] = {
                    str(address): int(value)
                    for address, value in sorted(memory.items(), key=lambda item: int(item[0]))
                }
    return result


def _reference_final_register_state(
    graph: Graph,
    state: SimulationState,
) -> dict[str, dict[str, int]]:
    if not any(node.kind == "ExecuteAlu" for node in graph.nodes):
        return {}
    if "instrs" not in state.input_tokens or "regs0" not in state.initial_service_states:
        return {}

    program = [copy.deepcopy(token.value) for token in state.input_tokens["instrs"]]
    regs0_state = state.initial_service_states.get("regs0", {})
    if not isinstance(regs0_state, dict):
        return {}
    initial_registers = regs0_state.get("registers", {})
    if not isinstance(initial_registers, dict):
        initial_registers = {}
    try:
        if _is_testcpu_graph(graph):
            if "mem0" in state.initial_service_states:
                memory = _initial_memory_for_reference(state)
                result = execute_testcpu_reference_state(program, initial_registers, memory)
                return {"regs0": result["registers"]}
            return {"regs0": execute_testcpu_reference(program, initial_registers)}
        return {"regs0": execute_minipipe_reference(program, initial_registers)}
    except (ReferenceError, TestCPUReferenceError) as exc:
        raise SimulationError(str(exc)) from exc


def _reference_final_memory_state(
    graph: Graph,
    state: SimulationState,
) -> dict[str, dict[str, int]]:
    if not _is_testcpu_graph(graph):
        return {}
    if "instrs" not in state.input_tokens or "mem0" not in state.initial_service_states:
        return {}

    program = [copy.deepcopy(token.value) for token in state.input_tokens["instrs"]]
    regs0_state = state.initial_service_states.get("regs0", {})
    initial_registers = regs0_state.get("registers", {}) if isinstance(regs0_state, dict) else {}
    if not isinstance(initial_registers, dict):
        initial_registers = {}
    try:
        result = execute_testcpu_reference_state(
            program,
            initial_registers,
            _initial_memory_for_reference(state),
        )
        return {"mem0": result["memory"]}
    except TestCPUReferenceError as exc:
        raise SimulationError(str(exc)) from exc


def _initial_memory_for_reference(state: SimulationState) -> dict[str, int]:
    mem0_state = state.initial_service_states.get("mem0", {})
    memory = mem0_state.get("memory", {}) if isinstance(mem0_state, dict) else {}
    return memory if isinstance(memory, dict) else {}


def _architectural_state_safety(state: SimulationState) -> dict[str, Any]:
    canceled_token_commits = sum(
        1 for entry in state.commit_trace if _is_canceled_value(entry.get("value"))
    )
    committed_rollbacks = sum(
        len(entry.get("committed_pcs") or []) for entry in state.rollback_trace
    )
    commit_by_fetch = {
        entry["value"]["fetch_id"]: entry["step"]
        for entry in state.commit_trace
        if isinstance(entry["value"], dict) and "fetch_id" in entry["value"]
    }
    for entry in state.pipeline_canceled_token_trace:
        commit_step = commit_by_fetch.get(entry["fetch_id"])
        if commit_step is not None:
            if commit_step <= entry["step"]:
                committed_rollbacks += 1
            else:
                canceled_token_commits += 1
    commit_steps = [int(entry.get("step", 0)) for entry in state.commit_trace]
    writes_after_commit = all(
        commit_by_fetch.get(entry.get("fetch_id"), entry["step"]) < entry["step"]
        if state.program is not None
        else any(commit_step <= entry["step"] for commit_step in commit_steps)
        for entry in state.writeback_trace
    )
    return {
        "canceled_token_commits": canceled_token_commits,
        "committed_rollbacks": committed_rollbacks,
        "arch_state_only_changes_after_commit": writes_after_commit,
    }


def _retire_testcpu_instruction(state: SimulationState, committed: dict[str, Any], step: int) -> None:
    program = state.program
    assert program is not None
    pc = committed["pc"]
    op = committed["op"]
    branch = committed.get("branch")
    fallthrough = pc + 1
    next_pc = fallthrough
    instruction_step = len(state.pc_trace) + 1
    if branch is not None:
        target = branch["target"]
        if target > len(program.instructions):
            raise SimulationError(f"branch target out of range 0..{len(program.instructions)}: {target}")
        if branch["taken"]:
            next_pc = target
        state.branch_decision_trace.append({
            "step": instruction_step, "pc": pc, "op": op, "next_pc": next_pc, **branch,
        })
    redirect = next_pc != fallthrough
    retirement = program.commit_window.retire(committed["fetch_id"], redirect)
    if retirement is None:
        raise SimulationError("TestCPU retirement requires the committed fetch ID")
    program.commit_window, canceled_id = retirement
    if canceled_id is not None:
        _cancel_testcpu_prefetch(state, pc, next_pc, canceled_id, step)
    if redirect:
        program.fetch_pc = next_pc
        flush = describe_testcpu_flush(program.instructions, pc, next_pc, instruction_step, op)
        if flush is not None:
            event, rollback, canceled = flush
            state.flush_trace.append(event)
            state.rollback_trace.append(rollback)
            state.canceled_token_trace.extend(canceled)
    state.pc_trace.append({
        "step": instruction_step,
        "pc": pc,
        "op": op,
        "target": branch["target"] if branch is not None else None,
        "taken": branch["taken"] if branch is not None else None,
        "next_pc": next_pc,
    })
    program.pc = next_pc
    state.input_offsets["instrs"] = instruction_step


def _cancel_testcpu_prefetch(state: SimulationState, pc: int, target: int, canceled_id: int, step: int) -> None:
    queues = [(channel.id, channel.queue) for channel in state.channels.values()]
    queues.extend((node.id, node.storage) for node in state.nodes.values() if node.storage)
    for location, queue in queues:
        for index, token in enumerate(queue):
            if token.id != canceled_id:
                continue
            queue.pop(index)
            state.pipeline_canceled_token_trace.append({
                "step": step, "fetch_id": token.id, "pc": token.instruction_pc,
                "trigger_pc": pc, "target": target, "location": location,
            })
            return
    raise SimulationError(f"TestCPU canceled fetch ID {canceled_id} was absent from the pipeline")


def _is_testcpu_graph(graph: Graph) -> bool:
    if graph.function in {"testcpu", "tiny_riscv"}:
        return True
    return any(node.metadata.get("demonstrator") == "TestCPU" for node in graph.nodes)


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
    if state.program is not None and state.program.pc < len(state.program.instructions):
        return False
    inputs_done = all(
        state.input_offsets.get(node.id, 0) >= len(state.input_tokens.get(node.id, []))
        for node in graph.nodes
        if node.kind == "Input"
    )
    channels_empty = all(not channel.queue for channel in state.channels.values())
    storages_empty = all(not node_state.storage for node_state in state.nodes.values())
    return inputs_done and channels_empty and storages_empty


def _check_static_simulator_invariants(graph: Graph) -> None:
    for node in graph.nodes:
        if node.kind == "Drop" and node.outputs:
            raise SimulationError(
                f"simulator invariant violation: drop node {node.id} cannot produce output"
            )
        if node.kind == "Buffer" and int(node.metadata.get("depth", 0)) <= 0:
            raise SimulationError(
                f"simulator invariant violation: buffer node {node.id} has non-positive depth"
            )
        if node.kind in {"Reduce", "Window"} and int(node.metadata.get("size", 0)) <= 0:
            raise SimulationError(
                f"simulator invariant violation: {node.kind.lower()} node {node.id} has non-positive size"
            )
        if node.kind == "Feedback" and int(node.metadata.get("limit", 0)) <= 0:
            raise SimulationError(
                f"simulator invariant violation: feedback node {node.id} has non-positive limit"
            )
        if node.kind == "Merge" and node.metadata.get("policy") not in {
            "PriorityLeft",
            "PriorityRight",
            "Fair",
        }:
            raise SimulationError(
                f"simulator invariant violation: merge node {node.id} has unsupported policy"
            )
        if node.kind == "ServiceCall":
            if not node.metadata.get("service_id"):
                raise SimulationError(
                    f"simulator invariant violation: service_call node {node.id} has no service_id"
                )
            if not node.metadata.get("ordering_domain"):
                raise SimulationError(
                    f"simulator invariant violation: service_call node {node.id} has no ordering_domain"
                )
        if node.kind == "Commit" and node.metadata.get("input_value_state") != "speculative":
            raise SimulationError(
                f"simulator invariant violation: commit node {node.id} requires speculative input"
            )


def _snapshot_node_state(
    graph: Graph,
    state: SimulationState,
    node: Node,
) -> dict[str, Any]:
    input_channels = _input_channels(graph, node)
    output_channels = _output_channels(graph, node)
    return {
        "inputs": {channel.id: list(state.channels[channel.id].queue) for channel in input_channels},
        "outputs": {channel.id: list(state.channels[channel.id].queue) for channel in output_channels},
        "input_ports": {channel.id: channel.target.port for channel in input_channels},
        "output_ports": {channel.id: channel.source.port for channel in output_channels},
        "storage": list(state.nodes[node.id].storage),
        "accumulator": copy.deepcopy(state.nodes[node.id].accumulator),
        "initialized": state.nodes[node.id].initialized,
        "collected": list(state.outputs.get(node.id, [])),
        "services": copy.deepcopy(state.service_states),
    }


def _check_dynamic_simulator_invariants(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
) -> None:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    message = f"simulator invariant violation at {node.id}"

    if node.kind == "Map" and (len(consumed) != 1 or len(produced) != 1):
        raise SimulationError(f"{message}: map must consume one and produce one")
    if node.kind == "Decode" and (len(consumed) != 1 or len(produced) != 1):
        raise SimulationError(f"{message}: decode must consume one and produce one")
    if node.kind == "ReadOperands" and (len(consumed) != 1 or len(produced) != 1):
        raise SimulationError(f"{message}: read_operands must consume one and produce one")
    if node.kind == "ExecuteAlu" and (len(consumed) != 1 or len(produced) != 1):
        raise SimulationError(f"{message}: execute_alu must consume one and produce one")
    if node.kind == "SpeculativeTag":
        if len(consumed) != 1 or len(produced) != 1:
            raise SimulationError(f"{message}: speculative tag must consume one and produce one")
        if produced[0]["value"].get("state") != "speculative":
            raise SimulationError(f"{message}: speculative tag produced non-speculative value")
    if node.kind == "Commit":
        if len(consumed) != 1 or len(produced) != 1:
            raise SimulationError(f"{message}: commit must consume one and produce one")
        if consumed[0]["value"].get("state") != "speculative":
            raise SimulationError(f"{message}: commit consumed non-speculative value")
        if produced[0]["value"].get("state") != "committed":
            raise SimulationError(f"{message}: commit produced non-committed value")
    if node.kind == "Filter" and (len(consumed) != 1 or len(produced) not in {0, 1}):
        raise SimulationError(f"{message}: filter must consume one and produce zero or one")
    if node.kind == "Buffer":
        depth = int(node.metadata.get("depth", 1))
        if len(after["storage"]) > depth:
            raise SimulationError(f"{message}: buffer occupancy exceeded depth")
    if node.kind == "Delay":
        if len(produced) != 1 or len(consumed) not in {0, 1}:
            raise SimulationError(f"{message}: delay emits one initial or one accepted token")
    if node.kind in {"Scan", "Feedback"} and (len(consumed) != 1 or len(produced) != 1):
        raise SimulationError(f"{message}: scan must consume one and produce one")
    if node.kind in {"Reduce", "Window"}:
        size = int(node.metadata.get("size", 0))
        if len(after["storage"]) > size:
            raise SimulationError(f"{message}: collection exceeded declared size")
        if not ((len(consumed) == 1 and not produced) or (not consumed and len(produced) == 1)):
            raise SimulationError(f"{message}: collection must either accept or emit exactly once")
    if node.kind == "Route" and (len(consumed) != 1 or len(produced) != 1):
        raise SimulationError(f"{message}: route must consume one and produce on exactly one output")
    if node.kind.startswith("Join") and (len(consumed) != len(node.inputs) or len(produced) != 1):
        raise SimulationError(f"{message}: join must consume all inputs and produce one tuple")
    if node.kind == "Fork" and (len(consumed) != 1 or len(produced) != len(node.outputs)):
        raise SimulationError(f"{message}: fork must consume one and produce one per output")
    if node.kind == "Drop" and (len(consumed) != 1 or produced):
        raise SimulationError(f"{message}: drop must consume one and produce no output")
    if node.kind == "Merge" and (len(consumed) != 1 or len(produced) != 1):
        raise SimulationError(f"{message}: merge must consume exactly one input and produce one output")
    if node.kind == "ServiceCall":
        if len(consumed) != 1 or len(produced) != 1:
            raise SimulationError(
                f"{message}: service_call must consume one request and produce one response"
            )
        if node.metadata.get("service_type") == "Counter" and node.metadata.get("method") == "inc":
            service_id = str(node.metadata.get("service_id"))
            before_state = int(before["services"].get(service_id, 0))
            after_state = int(after["services"].get(service_id, 0))
            delta = int(consumed[0]["value"])
            response = int(produced[0]["value"])
            if after_state != (before_state + delta) % (1 << 32):
                raise SimulationError(f"{message}: counter state update does not match delta")
            if response != after_state:
                raise SimulationError(f"{message}: counter response does not match updated state")
        if node.metadata.get("service_type") == "RegFile" and node.metadata.get("method") == "write":
            if consumed[0]["value"].get("state") != "committed":
                raise SimulationError(f"{message}: regfile write consumed non-committed value")
            if produced[0]["value"] != "Ack":
                raise SimulationError(f"{message}: regfile write did not produce Ack")
        if node.metadata.get("service_type") == "RegFile" and node.metadata.get("method") == "read":
            if not isinstance(produced[0]["value"], int):
                raise SimulationError(f"{message}: regfile read did not produce UInt<32>")
        if node.metadata.get("service_type") == "MemoryService" and node.metadata.get("method") == "write":
            if consumed[0]["value"].get("state") != "committed":
                raise SimulationError(f"{message}: memory write consumed non-committed value")
            if produced[0]["value"] != "Ack":
                raise SimulationError(f"{message}: memory write did not produce Ack")
            service_id = str(node.metadata.get("service_id"))
            address = _memory_address_from_node(node, consumed[0]["value"].get("value"))
            before_memory = before["services"].get(service_id, {}).get("memory", {})
            after_memory = after["services"].get(service_id, {}).get("memory", {})
            committed_value = int(consumed[0]["value"].get("value"))
            if int(after_memory.get(str(address), 0)) != (committed_value & 0xFFFFFFFF):
                raise SimulationError(f"{message}: memory write did not update addressed word")
            if not isinstance(before_memory, dict):
                raise SimulationError(f"{message}: malformed memory state before write")
        if node.metadata.get("service_type") == "MemoryService" and node.metadata.get("method") == "read":
            if not isinstance(produced[0]["value"], int):
                raise SimulationError(f"{message}: memory read did not produce UInt<32>")


def _make_trace_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    entry: dict[str, Any] = {
        "step": step,
        "fired_node": node.id,
        "operator": node.kind,
        "consumed_tokens": consumed,
        "produced_tokens": produced,
    }
    if node.kind == "Buffer":
        entry["buffer_occupancy"] = {
            "before": len(before["storage"]),
            "after": len(after["storage"]),
        }
    if node.kind == "Merge" and consumed:
        port = consumed[0].get("port")
        entry["merge_decision"] = "left" if port == "in0" else "right"
    if node.kind == "ServiceCall":
        service_id = str(node.metadata.get("service_id"))
        entry["service_call"] = {
            "service_id": service_id,
            "method": node.metadata.get("method"),
            "ordering_domain": node.metadata.get("ordering_domain"),
            "state_before": before["services"].get(service_id),
            "state_after": after["services"].get(service_id),
        }
    if node.kind == "Commit":
        entry["commit"] = {
            "input_state": consumed[0]["value"].get("state") if consumed else None,
            "output_state": produced[0]["value"].get("state") if produced else None,
        }
    if node.kind in {"Decode", "ReadOperands", "ExecuteAlu"} and produced:
        entry["pipeline_stage"] = {
            "seq": produced[0]["value"].get("seq") if isinstance(produced[0]["value"], dict) else None,
            "stage": node.kind,
        }
    return entry


def _make_service_call_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    service_id = str(node.metadata.get("service_id"))
    return {
        "step": step,
        "node": node.id,
        "service_id": service_id,
        "method": node.metadata.get("method"),
        "ordering_domain": node.metadata.get("ordering_domain"),
        "state_before": before["services"].get(service_id),
        "state_after": after["services"].get(service_id),
        "consumed_effect_token": consumed[0] if consumed else None,
        "produced_effect_token": produced[0] if produced else None,
    }


def _make_regfile_call_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    service_id = str(node.metadata.get("service_id"))
    before_registers = before["services"].get(service_id, {}).get("registers", {})
    after_registers = after["services"].get(service_id, {}).get("registers", {})
    value = None
    provenance = {}
    reg_id = str(node.metadata.get("register_id", "0"))
    if node.metadata.get("method") == "write" and consumed:
        committed = _unwrap_tagged_value(consumed[0]["value"], "committed")
        if node.metadata.get("register_id_source") == "token.rd":
            reg_id = str(int(committed["rd"]))
            value = int(committed["value"])
            if "fetch_id" in committed:
                provenance = {key: committed[key] for key in ("fetch_id", "pc", "seq")}
        else:
            value = int(committed)
    elif node.metadata.get("method") == "read" and produced:
        value = produced[0]["value"]
    return {
        "step": step,
        "node": node.id,
        "service_id": service_id,
        "method": node.metadata.get("method"),
        "ordering_domain": node.metadata.get("ordering_domain"),
        "register_id": int(reg_id),
        "value": value,
        "state_before": before_registers.get(reg_id, 0),
        "state_after": after_registers.get(reg_id, 0),
        **provenance,
    }


def _make_memory_call_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    service_id = str(node.metadata.get("service_id"))
    before_memory = before["services"].get(service_id, {}).get("memory", {})
    after_memory = after["services"].get(service_id, {}).get("memory", {})
    token_value = consumed[0]["value"] if consumed else None
    if isinstance(token_value, dict) and token_value.get("state") == "committed":
        token_value = token_value.get("value")
    address = _memory_address_from_node(node, token_value)
    value = None
    if node.metadata.get("method") == "write" and consumed:
        value = token_value
    elif node.metadata.get("method") == "read" and produced:
        value = produced[0]["value"]
    return {
        "step": step,
        "node": node.id,
        "service_id": service_id,
        "method": node.metadata.get("method"),
        "ordering_domain": node.metadata.get("ordering_domain"),
        "address": address,
        "value": value,
        "state_before": before_memory.get(str(address), 0) if isinstance(before_memory, dict) else None,
        "state_after": after_memory.get(str(address), 0) if isinstance(after_memory, dict) else None,
    }


def _make_testcpu_memory_read_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    produced = _produced_tokens(before, after, node)
    result = produced[0]["value"] if produced else {}
    address = _validate_testcpu_result_address(result) if isinstance(result, dict) else 0
    before_memory = before["services"].get("mem0", {}).get("memory", {})
    after_memory = after["services"].get("mem0", {}).get("memory", {})
    return {
        "step": step,
        "node": node.id,
        "service_id": "mem0",
        "method": "read",
        "ordering_domain": "service:mem0",
        "address": address,
        "value": int(result.get("value", 0)) if isinstance(result, dict) else 0,
        "state_before": before_memory.get(str(address), 0) if isinstance(before_memory, dict) else None,
        "state_after": after_memory.get(str(address), 0) if isinstance(after_memory, dict) else None,
    }


def _make_testcpu_memory_writeback_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any] | None:
    consumed = _consumed_tokens(before, after)
    if not consumed:
        return None
    committed = _unwrap_tagged_value(consumed[0]["value"], "committed")
    if not isinstance(committed, dict) or committed.get("op") != "Store":
        return None
    address = _validate_testcpu_result_address(committed)
    before_memory = before["services"].get("mem0", {}).get("memory", {})
    after_memory = after["services"].get("mem0", {}).get("memory", {})
    return {
        "step": step,
        "node": node.id,
        "service_id": "mem0",
        "method": "write",
        "ordering_domain": "service:mem0",
        "address": address,
        "value": int(committed.get("store_value", committed.get("value", 0))) & 0xFFFFFFFF,
        "state_before": before_memory.get(str(address), 0) if isinstance(before_memory, dict) else None,
        "state_after": after_memory.get(str(address), 0) if isinstance(after_memory, dict) else None,
    }


def _make_commit_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    return {
        "step": step,
        "node": node.id,
        "input_state": consumed[0]["value"].get("state") if consumed else None,
        "output_state": produced[0]["value"].get("state") if produced else None,
        "value": produced[0]["value"].get("value") if produced else None,
    }


def _make_instruction_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    return {
        "step": step,
        "node": node.id,
        "instr": consumed[0]["value"] if consumed else None,
        "decoded": produced[0]["value"] if produced else None,
    }


def _make_decoded_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    produced = _produced_tokens(before, after, node)
    return {
        "step": step,
        "node": node.id,
        "decoded": produced[0]["value"] if produced else None,
    }


def _make_operand_read_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    return {
        "step": step,
        "node": node.id,
        "service_id": node.metadata.get("service_id"),
        "decoded": consumed[0]["value"] if consumed else None,
        "operands": produced[0]["value"] if produced else None,
    }


def _make_execution_entry(
    node: Node,
    before: dict[str, Any],
    after: dict[str, Any],
    step: int,
) -> dict[str, Any]:
    consumed = _consumed_tokens(before, after)
    produced = _produced_tokens(before, after, node)
    result = produced[0]["value"] if produced else None
    op = result.get("op") if isinstance(result, dict) else None
    return {
        "step": step,
        "node": node.id,
        "operands": consumed[0]["value"] if consumed else None,
        "exec_result": result,
        "op": op,
        "effective_address": result.get("address") if isinstance(result, dict) else None,
        "memory_value": result.get("value") if isinstance(result, dict) and op == "Load" else None,
        "store_value": result.get("store_value") if isinstance(result, dict) and op == "Store" else None,
    }


def _consumed_tokens(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    consumed: list[dict[str, Any]] = []
    for channel_id, before_queue in before["inputs"].items():
        after_queue = after["inputs"].get(channel_id, [])
        count = max(0, len(before_queue) - len(after_queue))
        port = before["input_ports"].get(channel_id)
        for token in before_queue[:count]:
            consumed.append(_trace_token(token, channel_id, port))
    return consumed


def _produced_tokens(
    before: dict[str, Any],
    after: dict[str, Any],
    node: Node,
) -> list[dict[str, Any]]:
    produced: list[dict[str, Any]] = []
    for channel_id, after_queue in after["outputs"].items():
        before_queue = before["outputs"].get(channel_id, [])
        count = max(0, len(after_queue) - len(before_queue))
        port = after["output_ports"].get(channel_id)
        for token in after_queue[-count:] if count else []:
            produced.append(_trace_token(token, channel_id, port))
    if node.kind == "Output":
        count = max(0, len(after["collected"]) - len(before["collected"]))
        for token in after["collected"][-count:] if count else []:
            produced.append(_trace_token(token, "<external output>", "out"))
    return produced


def _trace_token(token: Token, channel_id: str, port: str | None) -> dict[str, Any]:
    return {
        "token_id": token.id,
        "value": _jsonable(token.value),
        "channel": channel_id,
        "port": port,
    }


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
