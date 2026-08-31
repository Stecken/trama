from __future__ import annotations

from dataclasses import dataclass

from .model import Node


@dataclass(frozen=True)
class ObligationSpec:
    semantic_version: str
    obligation_id: str
    obligation_kind: str
    natural_language_description: str
    simulator_check_name: str | None
    sva_monitor_name: str | None
    severity: str
    formal_status: str
    expected_harness: str
    formal_reason: str = ""


@dataclass(frozen=True)
class OperatorSemantics:
    id: str
    operator: str
    inputs_outputs: str
    token_consumption: str
    token_production: str
    ordering: str
    backpressure: str
    capacity: str
    safety: tuple[str, ...]
    liveness: str
    obligations: tuple[str, ...]
    lowering_tests: tuple[str, ...]

    @property
    def semantic_version(self) -> str:
        return self.id

    @property
    def obligation_specs(self) -> tuple[ObligationSpec, ...]:
        return OBLIGATION_DETAILS.get(self.id, ())


OPERATOR_SEMANTICS: dict[str, OperatorSemantics] = {
    "map.v0.1": OperatorSemantics(
        id="map.v0.1",
        operator="map",
        inputs_outputs="Stream<A> -> pure function A -> B -> Stream<B>",
        token_consumption="Consumes exactly one input token per firing.",
        token_production="Produces exactly one output token f(a) per consumed input token.",
        ordering="Preserves input order on the output stream.",
        backpressure="Propagates downstream backpressure upstream; v0.1 has no hidden queue.",
        capacity="Introduces no storage capacity; adjacent channels must be positive and finite.",
        safety=(
            "no output without corresponding input",
            "no duplication",
            "no discard",
            "pure function result",
            "order preserved",
        ),
        liveness=(
            "If input is available, downstream eventually accepts, and the function unit is live, "
            "the corresponding output eventually appears."
        ),
        obligations=(
            "MAP_CONSUMES_ONE",
            "MAP_PRODUCES_ONE",
            "MAP_PRESERVES_ORDER",
            "MAP_BACKPRESSURE",
            "MAP_FUNCTION_PURITY",
        ),
        lowering_tests=(
            "one Map node",
            "one input port and one output port",
            "semantics metadata is map.v0.1",
            "function metadata is preserved",
            "adjacent channels have positive capacity",
        ),
    ),
    "filter.v0.1": OperatorSemantics(
        id="filter.v0.1",
        operator="filter",
        inputs_outputs="Stream<A> -> pure predicate A -> Bool -> Stream<A>",
        token_consumption="Consumes exactly one input token per predicate evaluation.",
        token_production="Produces one unchanged output token when the predicate is true, otherwise zero.",
        ordering="Preserves relative order of all passing tokens.",
        backpressure="Backpressures on passing tokens when downstream cannot accept; false tokens may drop locally.",
        capacity="Introduces no storage capacity; adjacent channels must be positive and finite.",
        safety=(
            "output implies consumed input",
            "zero-or-one output per input",
            "explicit predicate-controlled discard",
            "no duplication",
            "passing order preserved",
        ),
        liveness=(
            "If input is available and the predicate unit is live, processing eventually completes "
            "when the predicate is false or downstream eventually accepts."
        ),
        obligations=(
            "FILTER_CONSUMES_ONE",
            "FILTER_PRODUCES_ZERO_OR_ONE",
            "FILTER_OUTPUT_IMPLIES_INPUT",
            "FILTER_PRESERVES_PASS_ORDER",
            "FILTER_BACKPRESSURE_ON_PASS",
            "FILTER_PREDICATE_PURITY",
        ),
        lowering_tests=(
            "one Filter node",
            "one input port and one output port",
            "semantics metadata is filter.v0.1",
            "predicate metadata is preserved",
            "discard metadata is explicit",
        ),
    ),
    "buffer.v0.1": OperatorSemantics(
        id="buffer.v0.1",
        operator="buffer",
        inputs_outputs="Stream<A> plus depth N -> Stream<A>",
        token_consumption="Consumes one input token when occupancy is less than depth.",
        token_production="Produces one output token when occupancy is non-zero and downstream accepts.",
        ordering="FIFO order: tokens leave in the order they enter.",
        backpressure="Backpressures input when full; cannot produce when empty.",
        capacity="Depth must be a positive compile-time integer owned by the Buffer node.",
        safety=(
            "occupancy remains within 0..depth",
            "no enqueue when full",
            "no dequeue when empty",
            "FIFO order preserved",
            "no duplication or loss",
        ),
        liveness=(
            "If occupancy is non-zero and downstream eventually accepts, the oldest token eventually exits."
        ),
        obligations=(
            "BUFFER_CAPACITY_POSITIVE",
            "BUFFER_OCCUPANCY_BOUNDED",
            "BUFFER_NO_ENQUEUE_WHEN_FULL",
            "BUFFER_NO_DEQUEUE_WHEN_EMPTY",
            "BUFFER_FIFO_ORDER",
            "BUFFER_BACKPRESSURE_WHEN_FULL",
        ),
        lowering_tests=(
            "one Buffer node",
            "one input port and one output port",
            "semantics metadata is buffer.v0.1",
            "depth metadata is positive",
            "downstream channel capacity is not rewritten to the buffer depth",
        ),
    ),
    "feedback.v1.0": OperatorSemantics(
        id="feedback.v1.0", operator="feedback", inputs_outputs="Stream<A> plus initial state S, pure transition, and limit N -> Stream<S>",
        token_consumption="Consumes one input per transition, at most N transitions.", token_production="Produces one updated state per accepted input.", ordering="State feedback follows input order.",
        backpressure="Output blockage or exhausted limit blocks further input.", capacity="One state value and a positive compile-time transition bound.", safety=("bounded transitions", "one output per accepted input", "ordered state feedback"),
        liveness="Within the bound, available input progresses when downstream accepts.", obligations=("FEEDBACK_LIMIT_POSITIVE", "FEEDBACK_TRANSITIONS_BOUNDED", "FEEDBACK_STATE_ORDERED"),
        lowering_tests=("one Feedback node", "literal init", "positive limit", "pure function metadata"),
    ),
    "delay.v1.0": OperatorSemantics(
        id="delay.v1.0", operator="delay", inputs_outputs="Stream<A> plus init A -> Stream<A>",
        token_consumption="Emits init once, then consumes one token per firing.", token_production="Produces init once and then one output per input.",
        ordering="The initial token precedes all input tokens; input order is preserved.", backpressure="Emission waits for downstream capacity.",
        capacity="One explicit initial token; no unbounded hidden storage.", safety=("initial emitted exactly once", "input order preserved", "no input duplication"),
        liveness="With downstream acceptance, init and each available input eventually emit.", obligations=("DELAY_INITIAL_ONCE", "DELAY_PRESERVES_ORDER", "DELAY_BACKPRESSURE"),
        lowering_tests=("one Delay node", "literal init metadata", "one input and one output"),
    ),
    "scan.v1.0": OperatorSemantics(
        id="scan.v1.0", operator="scan", inputs_outputs="Stream<A> plus state S and pure (S,A)->S -> Stream<S>",
        token_consumption="Consumes one input per state transition.", token_production="Produces the updated state once per input.", ordering="State transitions follow input order.",
        backpressure="Does not consume while output is blocked.", capacity="One finite state value.", safety=("one output per input", "ordered state update", "pure transition"),
        liveness="Available input progresses when downstream accepts.", obligations=("SCAN_ONE_TO_ONE", "SCAN_STATE_ORDERED", "SCAN_FUNCTION_PURITY"),
        lowering_tests=("one Scan node", "literal init and function metadata"),
    ),
    "reduce.v1.0": OperatorSemantics(
        id="reduce.v1.0", operator="reduce", inputs_outputs="Stream<A> plus size N and pure (A,A)->A -> Stream<A>",
        token_consumption="Consumes exactly N tokens per complete non-overlapping group.", token_production="Produces one reduction per complete group.", ordering="Reduction is left-associated in input order.",
        backpressure="A complete group waits for downstream capacity.", capacity="Stores at most N tokens; N is positive.", safety=("bounded group", "one output per complete group", "ordered reduction"),
        liveness="Every complete group emits when downstream accepts.", obligations=("REDUCE_SIZE_POSITIVE", "REDUCE_GROUP_BOUNDED", "REDUCE_ONE_PER_GROUP"),
        lowering_tests=("one Reduce node", "positive size and function metadata"),
    ),
    "window.v1.0": OperatorSemantics(
        id="window.v1.0", operator="window", inputs_outputs="Stream<A> plus size N -> Stream<Tuple<A...>>",
        token_consumption="Consumes N tokens per complete non-overlapping window.", token_production="Produces one ordered tuple per complete window.", ordering="Tuple fields preserve input order.",
        backpressure="A complete window waits for downstream capacity.", capacity="Stores at most N tokens; N is positive.", safety=("bounded window", "one tuple per complete window", "tuple order preserved"),
        liveness="Every complete window emits when downstream accepts.", obligations=("WINDOW_SIZE_POSITIVE", "WINDOW_BOUNDED", "WINDOW_ORDERED"),
        lowering_tests=("one Window node", "positive size metadata"),
    ),
    "route.v1.0": OperatorSemantics(
        id="route.v1.0", operator="route", inputs_outputs="Stream<A> plus pure predicate -> (Stream<A>, Stream<A>)",
        token_consumption="Consumes one input only when its selected output accepts.", token_production="Produces exactly one token on exactly one branch.", ordering="Preserves order independently per branch.",
        backpressure="Only the selected output backpressures the input.", capacity="No hidden unbounded storage.", safety=("exclusive branch", "no duplication", "no discard", "pure predicate"),
        liveness="Input progresses when its selected branch accepts.", obligations=("ROUTE_EXCLUSIVE", "ROUTE_PRESERVES_BRANCH_ORDER", "ROUTE_PREDICATE_PURITY"),
        lowering_tests=("one Route node", "two outputs and predicate metadata"),
    ),
    "join.v0.1": OperatorSemantics(
        id="join.v0.1",
        operator="zip/join",
        inputs_outputs="Stream<A0> ... Stream<An> -> Stream<(A0, ..., An)>",
        token_consumption="Consumes exactly one token from every input stream per firing.",
        token_production="Produces exactly one tuple token per firing in source argument order.",
        ordering="The kth output tuple contains the kth consumed token from each input.",
        backpressure="Cannot output until all inputs and downstream are ready; blocked output backpressures inputs.",
        capacity="Introduces no unbounded storage; adjacent channels must be positive and finite.",
        safety=(
            "no output before all inputs are present",
            "one token from each input per tuple",
            "no duplication",
            "no discard",
            "tuple field order matches source argument order",
        ),
        liveness=(
            "If all inputs eventually provide their next token and downstream eventually accepts, "
            "the next tuple eventually appears under fair join control."
        ),
        obligations=(
            "JOIN_ARITY_AT_LEAST_TWO",
            "JOIN_CONSUMES_ALL_INPUTS",
            "JOIN_PRODUCES_ONE_TUPLE",
            "JOIN_NO_EARLY_OUTPUT",
            "JOIN_PRESERVES_INPUT_ORDER",
            "JOIN_BACKPRESSURE",
        ),
        lowering_tests=(
            "one JoinN node",
            "N input ports and one output port",
            "semantics metadata is join.v0.1",
            "arity metadata matches source arity",
            "tuple payload preserves source argument order",
        ),
    ),
    "fork.v0.3": OperatorSemantics(
        id="fork.v0.3",
        operator="fork",
        inputs_outputs="Stream<T> -> (Stream<T>, Stream<T>)",
        token_consumption="Consumes one input token only after both output transfers can complete.",
        token_production="Produces exactly one token on each of two output streams per input token.",
        ordering="Each output preserves the input token order.",
        backpressure="Backpressure from either output backpressures the input.",
        capacity="Introduces no hidden queues; v0.3 supports exactly two output streams.",
        safety=(
            "duplicates exactly once to each output",
            "waits for all output acceptances",
            "no early input acknowledgement",
            "per-output order preserved",
        ),
        liveness=(
            "If input is available and both outputs eventually accept, fork eventually completes."
        ),
        obligations=(
            "FORK_DUPLICATES_EXACTLY_ONCE",
            "FORK_WAITS_FOR_ALL_OUTPUTS",
            "FORK_NO_EARLY_ACK",
            "FORK_PRESERVES_ORDER",
        ),
        lowering_tests=(
            "one Fork node",
            "one input port and two output ports",
            "semantics metadata is fork.v0.3",
            "each output stream has a consumer",
        ),
    ),
    "drop.v0.3": OperatorSemantics(
        id="drop.v0.3",
        operator="drop",
        inputs_outputs="Stream<T> -> none",
        token_consumption="Consumes every input token explicitly.",
        token_production="Produces no output tokens.",
        ordering="Acknowledges input tokens in input order.",
        backpressure="Backpressures only while unable to complete the explicit discard handshake.",
        capacity="Introduces no output capacity and no storage.",
        safety=(
            "explicit terminal consume",
            "no output ports",
            "acknowledges only valid input",
            "no duplication",
        ),
        liveness="If input is available and drop is live, the token is eventually consumed.",
        obligations=(
            "DROP_CONSUMES_EXPLICITLY",
            "DROP_NO_OUTPUT",
            "DROP_ACKS_ONLY_VALID_INPUT",
        ),
        lowering_tests=(
            "one Drop node",
            "one input port and no output ports",
            "semantics metadata is drop.v0.3",
            "explicit_drop metadata is true",
        ),
    ),
    "merge.v0.3": OperatorSemantics(
        id="merge.v0.3",
        operator="merge",
        inputs_outputs="Stream<T>, Stream<T>, policy -> Stream<T>",
        token_consumption="Consumes exactly one token from one selected input per firing.",
        token_production="Produces exactly one output token with the selected input payload.",
        ordering="Preserves per-input order; cross-input ordering follows the declared policy.",
        backpressure="Blocked output backpressures the selected input.",
        capacity="Introduces no hidden unbounded storage; v0.3 supports exactly two inputs.",
        safety=(
            "output comes from a valid input",
            "no token duplication",
            "per-input order preserved",
            "policy declared",
            "input payload types match",
        ),
        liveness=(
            "If a selected input has a token and downstream eventually accepts, merge eventually emits; "
            "Fair policy adds a fairness assumption."
        ),
        obligations=(
            "MERGE_OUTPUT_FROM_VALID_INPUT",
            "MERGE_NO_TOKEN_DUPLICATION",
            "MERGE_PRESERVES_PER_INPUT_ORDER",
            "MERGE_POLICY_DECLARED",
        ),
        lowering_tests=(
            "one Merge node",
            "two input ports and one output port",
            "semantics metadata is merge.v0.3",
            "policy metadata is present",
            "input payload types match",
        ),
    ),
    "map_effect.v0.6": OperatorSemantics(
        id="map_effect.v0.6",
        operator="map_effect",
        inputs_outputs="Stream<A> -> effectful function A -> Effect<B> -> Stream<B>",
        token_consumption="Consumes exactly one input token per explicit effect invocation.",
        token_production="Produces exactly one response token when the effect completes.",
        ordering="Preserves stream order for calls routed to the same service-call node.",
        backpressure="Backpressures input while the service call or response output cannot proceed.",
        capacity="Introduces no hidden unbounded storage; service ordering is explicit in metadata.",
        safety=(
            "effectful work is not hidden in pure map",
            "one request per input token",
            "one response per completed request",
        ),
        liveness=(
            "If input is available, the service instance is live, and downstream eventually accepts, "
            "the response eventually appears."
        ),
        obligations=(
            "EFFECT_NOT_ALLOWED_IN_PURE_MAP",
        ),
        lowering_tests=(
            "map_effect lowers to an explicit ServiceCall node",
            "service metadata is present",
            "effect type metadata is present",
        ),
    ),
    "service_call.v0.6": OperatorSemantics(
        id="service_call.v0.6",
        operator="service_call",
        inputs_outputs="request stream plus declared service method -> response stream",
        token_consumption="Consumes exactly one request token per service invocation.",
        token_production="Produces exactly one typed response token per completed invocation.",
        ordering="Calls to the same service instance share an ordering domain.",
        backpressure="Backpressures request input while the service or response channel cannot accept progress.",
        capacity="Service calls use bounded request/response channels and no implicit queues.",
        safety=(
            "service_id is declared",
            "method is declared",
            "ordering domain is present",
            "one response per request",
        ),
        liveness=(
            "A live service eventually responds to each accepted request under its ordering discipline."
        ),
        obligations=(
            "SERVICE_CALL_CONSUMES_ONE",
            "SERVICE_CALL_PRODUCES_ONE_RESPONSE",
            "SERVICE_CALLS_TO_SAME_INSTANCE_ARE_ORDERED",
        ),
        lowering_tests=(
            "ServiceCall node has service_id",
            "ServiceCall node has method",
            "ServiceCall node has ordering_domain",
        ),
    ),
    "counter.inc.v0.6": OperatorSemantics(
        id="counter.inc.v0.6",
        operator="counter.inc",
        inputs_outputs="Stream<UInt<32>> delta -> Counter.inc -> Stream<UInt<32>> new_count",
        token_consumption="Consumes exactly one UInt<32> delta token per call.",
        token_production="Produces exactly one UInt<32> token equal to the updated counter value.",
        ordering="Updates to one Counter instance occur in the order requests are accepted.",
        backpressure="Backpressures input until the state update and response transfer can complete.",
        capacity="Counter state is a single bounded service state cell in the MVP model.",
        safety=(
            "state updates in request order",
            "response matches updated state",
            "no hidden mutation in pure logic",
        ),
        liveness="If the Counter service is live and downstream accepts, every accepted inc receives a response.",
        obligations=(
            "COUNTER_STATE_UPDATES_IN_ORDER",
            "COUNTER_RESPONSE_MATCHES_UPDATED_STATE",
        ),
        lowering_tests=(
            "counter.inc lowers to ServiceCall",
            "effect type is Effect<UInt<32>>",
            "ordering domain is service-local",
        ),
    ),
    "speculative_tag.v0.7": OperatorSemantics(
        id="speculative_tag.v0.7",
        operator="speculative",
        inputs_outputs="Stream<T> -> Stream<Speculative<T>>",
        token_consumption="Consumes exactly one plain input token per firing.",
        token_production="Produces exactly one Speculative<T> token per input token.",
        ordering="Preserves input order on the speculative output stream.",
        backpressure="Propagates downstream backpressure upstream; introduces no hidden queue.",
        capacity="Introduces no storage capacity; adjacent channels remain bounded.",
        safety=(
            "speculative tag is explicit",
            "no architectural state write is permitted from speculative value",
            "one output per input",
        ),
        liveness="If input is available and downstream accepts, the speculative token eventually appears.",
        obligations=(
            "SPECULATIVE_VALUE_CANNOT_WRITE_ARCH_STATE",
        ),
        lowering_tests=(
            "map(fn x => speculative(x)) lowers to SpeculativeTag",
            "output payload is Speculative<T>",
            "metadata marks output_value_state=speculative",
        ),
    ),
    "commit_in_order.v0.7": OperatorSemantics(
        id="commit_in_order.v0.7",
        operator="commit_in_order",
        inputs_outputs="Stream<Speculative<T>> -> Stream<Committed<T>>",
        token_consumption="Consumes exactly one Speculative<T> token per firing.",
        token_production="Produces exactly one Committed<T> token per input token.",
        ordering="Commits tokens in input stream order.",
        backpressure="Propagates downstream backpressure upstream; introduces no hidden queue.",
        capacity="Introduces no storage capacity; adjacent channels remain bounded.",
        safety=(
            "consumes only speculative input",
            "produces committed output",
            "preserves order",
        ),
        liveness="If input is available and downstream accepts, commit eventually produces the committed token.",
        obligations=(
            "COMMIT_CONSUMES_SPECULATIVE",
            "COMMIT_PRODUCES_COMMITTED",
            "COMMIT_PRESERVES_ORDER",
        ),
        lowering_tests=(
            "commit_in_order lowers to Commit",
            "input_value_state is speculative",
            "output_value_state is committed",
        ),
    ),
    "regfile.read.v0.7": OperatorSemantics(
        id="regfile.read.v0.7",
        operator="regfile.read",
        inputs_outputs="trigger stream plus RegFile.read(reg_id) -> Stream<UInt<32>>",
        token_consumption="Consumes exactly one trigger token per read call.",
        token_production="Produces exactly one UInt<32> token with the current committed register value.",
        ordering="RegFile calls to the same instance share an ordering domain.",
        backpressure="Backpressures input until the read response can be produced.",
        capacity="RegFile state is finite architectural state; request/response channels are bounded.",
        safety=(
            "read observes committed architectural state",
            "one response per request",
            "calls are ordered within the service instance",
        ),
        liveness="If the RegFile service is live and downstream accepts, every accepted read receives a response.",
        obligations=(
            "REGFILE_READ_RETURNS_CURRENT_COMMITTED_STATE",
            "REGFILE_SERVICE_CALLS_ARE_ORDERED",
        ),
        lowering_tests=(
            "regs0.read lowers to ServiceCall",
            "architectural_state metadata is true",
            "register_id metadata is present",
        ),
    ),
    "regfile.write.v0.7": OperatorSemantics(
        id="regfile.write.v0.7",
        operator="regfile.write",
        inputs_outputs="Stream<Committed<UInt<32>>> plus reg_id -> Stream<Ack>",
        token_consumption="Consumes exactly one Committed<UInt<32>> token per write call.",
        token_production="Produces exactly one Ack token per completed write.",
        ordering="Writes to the same RegFile instance update architectural state in accepted request order.",
        backpressure="Backpressures input until the write and Ack response can complete.",
        capacity="RegFile state is finite architectural state; request/response channels are bounded.",
        safety=(
            "requires committed value",
            "updates architectural state in order",
            "speculative values cannot write architectural state",
        ),
        liveness="If the RegFile service is live and downstream accepts, every accepted write receives an Ack.",
        obligations=(
            "REGFILE_WRITE_REQUIRES_COMMITTED_VALUE",
            "REGFILE_WRITE_UPDATES_ARCH_STATE_IN_ORDER",
            "REGFILE_SERVICE_CALLS_ARE_ORDERED",
        ),
        lowering_tests=(
            "regs0.write lowers to ServiceCall",
            "input_value_state is committed",
            "effect type is Effect<Ack>",
        ),
    ),
    "memory.read.v2.1": OperatorSemantics(
        id="memory.read.v2.1",
        operator="memory.read",
        inputs_outputs="trigger/address stream plus MemoryService.read(addr) -> Stream<UInt<32>>",
        token_consumption="Consumes exactly one request token per memory read call.",
        token_production="Produces exactly one UInt<32> response token with the addressed word.",
        ordering="MemoryService calls to the same instance share one ordering domain.",
        backpressure="Backpressures input until the read response can be produced.",
        capacity="Memory state is finite in the simulator fixture; request/response channels are bounded.",
        safety=(
            "read returns the current ordered memory state",
            "address must be aligned",
            "calls are ordered within the service instance",
        ),
        liveness="If the MemoryService is live and downstream accepts, every accepted read receives a response.",
        obligations=(
            "MEMORY_READ_RETURNS_CURRENT_STATE",
            "MEMORY_SERVICE_CALLS_ARE_ORDERED",
            "MEMORY_ADDRESS_ALIGNED",
        ),
        lowering_tests=(
            "mem0.read lowers to ServiceCall",
            "architectural_state metadata is true",
            "address metadata is present",
        ),
    ),
    "memory.write.v2.1": OperatorSemantics(
        id="memory.write.v2.1",
        operator="memory.write",
        inputs_outputs="Stream<Committed<UInt<32>>> plus aligned address -> Stream<Ack>",
        token_consumption="Consumes exactly one committed value per memory write call.",
        token_production="Produces exactly one Ack token per completed write.",
        ordering="Writes to one MemoryService instance update state in accepted request order.",
        backpressure="Backpressures input until the write and Ack response can complete.",
        capacity="Memory state is finite in the simulator fixture; request/response channels are bounded.",
        safety=(
            "writes require committed values",
            "writes update addressed memory in order",
            "address must be aligned",
        ),
        liveness="If the MemoryService is live and downstream accepts, every accepted write receives an Ack.",
        obligations=(
            "MEMORY_WRITE_REQUIRES_COMMITTED",
            "MEMORY_WRITE_UPDATES_STATE_IN_ORDER",
            "MEMORY_SERVICE_CALLS_ARE_ORDERED",
            "MEMORY_ADDRESS_ALIGNED",
        ),
        lowering_tests=(
            "mem0.write lowers to ServiceCall",
            "input_value_state is committed",
            "effect type is Effect<Ack>",
        ),
    ),
    "decode.v0.8": OperatorSemantics(
        id="decode.v0.8",
        operator="decode",
        inputs_outputs="Stream<Instr> -> Stream<DecodedInstr>",
        token_consumption="Consumes exactly one instruction token per firing.",
        token_production="Produces exactly one decoded instruction token per input instruction.",
        ordering="Preserves instruction order.",
        backpressure="Propagates downstream backpressure upstream.",
        capacity="Introduces no hidden unbounded storage.",
        safety=(
            "one decoded token per instruction",
            "unknown opcodes are rejected by the simulator",
            "instruction order is preserved",
        ),
        liveness="If input is available and downstream accepts, decode eventually produces a decoded token.",
        obligations=(
            "DECODE_PRODUCES_ONE_DECODED_INSTR",
            "PIPELINE_PRESERVES_INSTRUCTION_ORDER",
        ),
        lowering_tests=(
            "decode lowers to Decode",
            "output payload is DecodedInstr",
            "semantics metadata is decode.v0.8",
        ),
    ),
    "read_operands.v0.8": OperatorSemantics(
        id="read_operands.v0.8",
        operator="read_operands",
        inputs_outputs="Stream<DecodedInstr> plus RegFile -> Stream<Operands>",
        token_consumption="Consumes exactly one decoded instruction token per firing.",
        token_production="Produces exactly one operands token per decoded instruction.",
        ordering="Preserves instruction order and reads committed RegFile state.",
        backpressure="Propagates downstream backpressure upstream and waits for prior writeback in the MVP simulator.",
        capacity="Introduces no hidden unbounded storage.",
        safety=(
            "consumes decoded instruction",
            "reads current committed registers",
            "instruction order is preserved",
        ),
        liveness="If prior writebacks complete and downstream accepts, operand read eventually produces operands.",
        obligations=(
            "READ_OPERANDS_CONSUMES_DECODED_INSTR",
            "READ_OPERANDS_RETURNS_CURRENT_COMMITTED_REGS",
            "PIPELINE_PRESERVES_INSTRUCTION_ORDER",
        ),
        lowering_tests=(
            "read_operands lowers to ReadOperands",
            "service_id metadata is present",
            "output payload is Operands",
        ),
    ),
    "execute_alu.v0.8": OperatorSemantics(
        id="execute_alu.v0.8",
        operator="execute_alu",
        inputs_outputs="Stream<Operands> -> Stream<ExecResult>",
        token_consumption="Consumes exactly one operands token per firing.",
        token_production="Produces exactly one execution result token per operands token.",
        ordering="Preserves instruction order.",
        backpressure="Propagates downstream backpressure upstream.",
        capacity="Introduces no hidden unbounded storage.",
        safety=(
            "one execution result per operands token",
            "execution result is speculative before commit",
            "instruction order is preserved",
        ),
        liveness="If input is available and downstream accepts, ALU execution eventually produces a result.",
        obligations=(
            "EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT",
            "EXEC_RESULT_IS_SPECULATIVE_BEFORE_COMMIT",
            "PIPELINE_WRITEBACK_REQUIRES_COMMITTED",
            "PIPELINE_PRESERVES_INSTRUCTION_ORDER",
            "MINIPIPE_FINAL_STATE_MATCHES_SEQUENTIAL_SEMANTICS",
        ),
        lowering_tests=(
            "execute_alu lowers to ExecuteAlu",
            "output payload is ExecResult",
            "semantics metadata is execute_alu.v0.8",
        ),
    ),
    "testcpu.decode.v1.9": OperatorSemantics(
        id="testcpu.decode.v1.9",
        operator="testcpu.decode",
        inputs_outputs="Stream<Instr> -> Stream<DecodedInstr>",
        token_consumption="Consumes one TestCPU instruction token per decode firing.",
        token_production="Produces one decoded TestCPU instruction token per input instruction.",
        ordering="Preserves instruction order.",
        backpressure="Uses the surrounding pipeline backpressure.",
        capacity="Introduces no storage.",
        safety=(
            "decode validates TestCPU opcode and register fields",
            "one decoded token per instruction token",
        ),
        liveness="If input and downstream are available, decode can fire.",
        obligations=("TESTCPU_DECODE_ONE",),
        lowering_tests=("testcpu decode node carries TestCPU semantic metadata",),
    ),
    "testcpu.read_operands.v1.9": OperatorSemantics(
        id="testcpu.read_operands.v1.9",
        operator="testcpu.read_operands",
        inputs_outputs="Stream<DecodedInstr> plus RegFile -> Stream<Operands>",
        token_consumption="Consumes one decoded TestCPU instruction per firing.",
        token_production="Produces one operand bundle per decoded instruction.",
        ordering="Reads committed RegFile state in instruction order.",
        backpressure="Waits for prior writebacks in the MVP simulator.",
        capacity="Introduces no hidden unbounded storage.",
        safety=("operand values match current committed RegFile state",),
        liveness="If prior writebacks have completed and downstream accepts, operand read can fire.",
        obligations=("TESTCPU_READ_OPERANDS_CURRENT_COMMITTED_STATE",),
        lowering_tests=("testcpu read_operands node carries RegFile metadata",),
    ),
    "testcpu.execute_alu.v1.9": OperatorSemantics(
        id="testcpu.execute_alu.v1.9",
        operator="testcpu.execute_alu",
        inputs_outputs="Stream<Operands> -> Stream<ExecResult>",
        token_consumption="Consumes one TestCPU operand bundle per firing.",
        token_production="Produces one execution result per operand bundle.",
        ordering="Preserves instruction order.",
        backpressure="Uses the surrounding pipeline backpressure.",
        capacity="Introduces no storage.",
        safety=("ALU result matches the TestCPU ISA reference semantics",),
        liveness="If input and downstream are available, execute can fire.",
        obligations=("TESTCPU_EXECUTE_ALU_MATCHES_ISA",),
        lowering_tests=("testcpu execute_alu node carries TestCPU semantic metadata",),
    ),
    "testcpu.control_flow.v2.3": OperatorSemantics(
        id="testcpu.control_flow.v2.3",
        operator="testcpu.control_flow",
        inputs_outputs="Stream<Operands> plus reference PC model -> Stream<ExecResult>",
        token_consumption="Consumes one already-selected instruction operand bundle per firing.",
        token_production="Produces one execution result per executed instruction, including branch/jump acks.",
        ordering="The simulator feeds the pipeline in reference PC order and records PC decisions.",
        backpressure="Uses the surrounding pipeline backpressure.",
        capacity="The PC model has no hidden unbounded storage; bounded runs use max_steps.",
        safety=(
            "branch decisions match source operand values",
            "PC updates match the sequential TestCPU reference",
            "invalid targets are rejected",
            "max_steps bounds nonterminating control-flow fixtures",
        ),
        liveness="Unbounded branch progress is not asserted; loops require a finite max_steps bound.",
        obligations=(
            "BRANCH_DECISION_MATCHES_OPERANDS",
            "PC_UPDATES_MATCH_REFERENCE",
            "INVALID_BRANCH_TARGET_REJECTED",
            "MAX_STEPS_PREVENTS_INFINITE_LOOP",
        ),
        lowering_tests=("TestCPU control-flow semantics are attached to ExecuteAlu metadata",),
    ),
    "testcpu.tiny_riscv.v2.5": OperatorSemantics(
        id="testcpu.tiny_riscv.v2.5",
        operator="testcpu.tiny_riscv_mapping",
        inputs_outputs="Stream<structured tiny RISC-V-like Instr> -> TestCPU pipeline semantics",
        token_consumption="Consumes one structured tiny RISC-V-like instruction token per executed pipeline firing.",
        token_production="Produces the same TestCPU execution result shape as the mapped TestCPU instruction.",
        ordering="Uses the TestCPU reference PC and commit ordering.",
        backpressure="Uses the surrounding TestCPU pipeline backpressure.",
        capacity="Introduces no hidden storage; binary decoding is intentionally absent.",
        safety=(
            "structured tokens map to documented TestCPU operations",
            "final RegFile and MemoryService state match the reference interpreter",
            "no binary RISC-V encoding support is claimed",
        ),
        liveness="No additional liveness is asserted beyond the bounded TestCPU simulation.",
        obligations=(
            "TINY_RISCV_STRUCTURED_TOKEN_MAPPING",
            "TINY_RISCV_REFERENCE_MATCH",
            "TINY_RISCV_BINARY_ENCODING_DEFERRED",
        ),
        lowering_tests=("tiny_riscv entry carries TestCPU tiny RISC-V mapping metadata",),
    ),
    "testcpu.flush_rollback.v2.4": OperatorSemantics(
        id="testcpu.flush_rollback.v2.4",
        operator="testcpu.flush_rollback",
        inputs_outputs="Stream<Speculative<ExecResult>> plus explicit flush trace -> Stream<Committed<ExecResult>>",
        token_consumption="Consumes speculative results that have not been canceled.",
        token_production="Produces committed results only for non-canceled speculative tokens.",
        ordering="Flush events are generated at branch boundaries and commits remain in executed program order.",
        backpressure="Uses the surrounding commit and writeback backpressure.",
        capacity="Canceled-token metadata is trace-only in v2.4 and introduces no hidden storage.",
        safety=(
            "canceled speculative values cannot commit",
            "committed values cannot be rolled back",
            "branch-generated flush reaches wrong-path speculative tokens",
            "architectural state changes only after commit",
        ),
        liveness="Flush/rollback liveness beyond bounded traces is deferred.",
        obligations=(
            "CANCELED_TOKEN_CANNOT_COMMIT",
            "COMMITTED_TOKEN_CANNOT_ROLLBACK",
            "FLUSH_REACHES_SPECULATIVE_TOKENS",
            "ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT",
        ),
        lowering_tests=("TestCPU commit node carries flush/rollback trace obligations",),
    ),
    "testcpu.commit.v1.9": OperatorSemantics(
        id="testcpu.commit.v1.9",
        operator="testcpu.commit",
        inputs_outputs="Stream<Speculative<ExecResult>> -> Stream<Committed<ExecResult>>",
        token_consumption="Consumes one speculative TestCPU result per firing.",
        token_production="Produces one committed TestCPU result per firing.",
        ordering="Commits in input order.",
        backpressure="Uses the surrounding pipeline backpressure.",
        capacity="Introduces no storage.",
        safety=("writeback-visible results pass through commit first",),
        liveness="If input and downstream are available, commit can fire.",
        obligations=("TESTCPU_RESULT_SPECULATIVE_BEFORE_COMMIT",),
        lowering_tests=("testcpu commit node carries TestCPU semantic metadata",),
    ),
    "testcpu.writeback.v1.9": OperatorSemantics(
        id="testcpu.writeback.v1.9",
        operator="testcpu.writeback",
        inputs_outputs="Stream<Committed<ExecResult>> plus RegFile -> Stream<Ack>",
        token_consumption="Consumes one committed TestCPU result per writeback.",
        token_production="Produces one Ack per writeback request.",
        ordering="Writes architectural state in committed instruction order.",
        backpressure="Uses RegFile service backpressure.",
        capacity="RegFile state is finite architectural state.",
        safety=(
            "writeback accepts committed values only",
            "final RegFile state matches the sequential TestCPU reference",
        ),
        liveness="If the RegFile service and downstream are available, writeback can fire.",
        obligations=(
            "TESTCPU_WRITEBACK_REQUIRES_COMMITTED",
            "TESTCPU_FINAL_STATE_MATCHES_REFERENCE",
        ),
        lowering_tests=("testcpu writeback is an explicit RegFile service call",),
    ),
    "testcpu.load_store.v2.2": OperatorSemantics(
        id="testcpu.load_store.v2.2",
        operator="testcpu.load_store",
        inputs_outputs="Stream<Operands> plus MemoryService -> Stream<ExecResult>",
        token_consumption="Consumes one operand bundle per Load/Store-capable execution firing.",
        token_production="Produces one execution result carrying ALU or memory-operation metadata.",
        ordering="Preserves instruction order and records MemoryService read/write intent.",
        backpressure="Uses the surrounding pipeline backpressure.",
        capacity="Memory state is owned by the explicit mem0 MemoryService instance.",
        safety=(
            "Load reads memory before register writeback",
            "effective addresses are aligned",
            "Load/Store final state matches the sequential reference",
        ),
        liveness="If input and downstream are available, execute can fire.",
        obligations=(
            "LOAD_READS_MEMORY_BEFORE_WRITEBACK",
            "EFFECTIVE_ADDRESS_IS_ALIGNED",
            "LOAD_STORE_REFERENCE_MATCH",
        ),
        lowering_tests=("TestCPU Load/Store graph carries MemoryService metadata",),
    ),
    "testcpu.load_store_writeback.v2.2": OperatorSemantics(
        id="testcpu.load_store_writeback.v2.2",
        operator="testcpu.load_store_writeback",
        inputs_outputs="Stream<Committed<ExecResult>> plus RegFile/MemoryService -> Stream<Ack>",
        token_consumption="Consumes one committed TestCPU result per writeback.",
        token_production="Produces one Ack after RegFile writeback or committed Store.",
        ordering="Store memory updates occur after the commit boundary in program order.",
        backpressure="Uses the existing writeback service-call boundary.",
        capacity="Memory state is finite architectural state in the simulator model.",
        safety=(
            "Store writes only committed values",
            "Memory final state matches the sequential reference",
        ),
        liveness="If state services and downstream are available, writeback can fire.",
        obligations=(
            "STORE_REQUIRES_COMMITTED_VALUE",
            "MEMORY_STATE_MATCHES_REFERENCE",
        ),
        lowering_tests=("TestCPU writeback carries MemoryService metadata when mem0 is present",),
    ),
}


def _spec(
    semantic_version: str,
    obligation_id: str,
    obligation_kind: str,
    natural_language_description: str,
    simulator_check_name: str | None,
    severity: str = "assert",
    formal_status: str | None = None,
    expected_harness: str | None = None,
    formal_reason: str = "",
) -> ObligationSpec:
    resolved_status = formal_status or _default_formal_status(obligation_id, severity)
    resolved_harness = expected_harness or _default_expected_harness(semantic_version, resolved_status)
    resolved_reason = formal_reason or _default_formal_reason(resolved_status, severity)
    return ObligationSpec(
        semantic_version=semantic_version,
        obligation_id=obligation_id,
        obligation_kind=obligation_kind,
        natural_language_description=natural_language_description,
        simulator_check_name=simulator_check_name,
        sva_monitor_name=obligation_id,
        severity=severity,
        formal_status=resolved_status,
        expected_harness=resolved_harness,
        formal_reason=resolved_reason,
    )


_CHECKED_FORMAL_OBLIGATIONS = {
    "BUFFER_OCCUPANCY_BOUNDED",
    "BUFFER_NO_ENQUEUE_WHEN_FULL",
    "BUFFER_NO_DEQUEUE_WHEN_EMPTY",
    "BUFFER_BACKPRESSURE_WHEN_FULL",
    "FORK_DUPLICATES_EXACTLY_ONCE",
    "FORK_WAITS_FOR_ALL_OUTPUTS",
    "FORK_NO_EARLY_ACK",
    "JOIN_CONSUMES_ALL_INPUTS",
    "JOIN_PRODUCES_ONE_TUPLE",
    "JOIN_NO_EARLY_OUTPUT",
    "DROP_NO_OUTPUT",
    "DROP_ACKS_ONLY_VALID_INPUT",
    "MERGE_OUTPUT_FROM_VALID_INPUT",
    "MERGE_NO_TOKEN_DUPLICATION",
    "DECODE_PRODUCES_ONE_DECODED_INSTR",
    "READ_OPERANDS_CONSUMES_DECODED_INSTR",
    "EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT",
    "EXEC_RESULT_IS_SPECULATIVE_BEFORE_COMMIT",
    "PIPELINE_PRESERVES_INSTRUCTION_ORDER",
    "READ_OPERANDS_RETURNS_CURRENT_COMMITTED_REGS",
    "SPECULATIVE_VALUE_CANNOT_WRITE_ARCH_STATE",
    "EFFECT_NOT_ALLOWED_IN_PURE_MAP",
    "SERVICE_CALL_CONSUMES_ONE",
    "SERVICE_CALL_PRODUCES_ONE_RESPONSE",
    "SERVICE_CALLS_TO_SAME_INSTANCE_ARE_ORDERED",
}


_COMPONENT_SEMANTICS = {
    "map.v0.1",
    "filter.v0.1",
    "buffer.v0.1",
    "join.v0.1",
    "fork.v0.3",
    "drop.v0.3",
    "merge.v0.3",
}


_GRAPH_SEMANTICS = {
    "decode.v0.8",
    "read_operands.v0.8",
    "execute_alu.v0.8",
    "testcpu.decode.v1.9",
    "testcpu.read_operands.v1.9",
    "testcpu.execute_alu.v1.9",
    "testcpu.control_flow.v2.3",
    "testcpu.tiny_riscv.v2.5",
    "testcpu.flush_rollback.v2.4",
    "testcpu.commit.v1.9",
    "testcpu.writeback.v1.9",
    "testcpu.load_store.v2.2",
    "testcpu.load_store_writeback.v2.2",
}


def _default_formal_status(obligation_id: str, severity: str) -> str:
    if severity == "report_only":
        return "report_only"
    if severity in {"assume", "cover"}:
        return "report_only"
    if obligation_id in _CHECKED_FORMAL_OBLIGATIONS:
        return "checked"
    return "placeholder"


def _default_expected_harness(semantic_version: str, formal_status: str) -> str:
    if formal_status == "report_only":
        return "none"
    if semantic_version in _COMPONENT_SEMANTICS:
        return "component"
    if semantic_version in _GRAPH_SEMANTICS:
        return "graph"
    return "node"


def _default_formal_reason(formal_status: str, severity: str) -> str:
    if formal_status == "checked":
        return ""
    if formal_status == "report_only":
        if severity == "assume":
            return "modeled as an assumption, not asserted by the formal harness"
        if severity == "cover":
            return "covered for reachability only, not asserted as a safety property"
        return "recorded for traceability but not asserted by bounded formal harnesses through v2.11"
    if formal_status == "unsupported":
        return "unsupported by the current bounded formal harness"
    return "placeholder harness is not strong enough to prove this obligation yet"


OBLIGATION_DETAILS: dict[str, tuple[ObligationSpec, ...]] = {
    "feedback.v1.0": (
        _spec("feedback.v1.0", "FEEDBACK_LIMIT_POSITIVE", "boundedness", "feedback transition limit is positive", "feedback_limit_positive"),
        _spec("feedback.v1.0", "FEEDBACK_TRANSITIONS_BOUNDED", "boundedness", "feedback never exceeds its transition limit", "feedback_transitions_bounded"),
        _spec("feedback.v1.0", "FEEDBACK_STATE_ORDERED", "safety", "feedback state updates follow input order", "feedback_state_ordered"),
    ),
    "delay.v1.0": (
        _spec("delay.v1.0", "DELAY_INITIAL_ONCE", "safety", "delay emits its initial token exactly once", "delay_initial_once"),
        _spec("delay.v1.0", "DELAY_PRESERVES_ORDER", "safety", "delay preserves input order after init", "delay_preserves_order"),
        _spec("delay.v1.0", "DELAY_BACKPRESSURE", "boundedness", "delay respects downstream capacity", "delay_backpressure"),
    ),
    "scan.v1.0": (
        _spec("scan.v1.0", "SCAN_ONE_TO_ONE", "safety", "scan emits one updated state per input", "scan_one_to_one"),
        _spec("scan.v1.0", "SCAN_STATE_ORDERED", "safety", "scan updates state in input order", "scan_state_ordered"),
        _spec("scan.v1.0", "SCAN_FUNCTION_PURITY", "assumption", "scan transition is pure", None, severity="assume"),
    ),
    "reduce.v1.0": (
        _spec("reduce.v1.0", "REDUCE_SIZE_POSITIVE", "boundedness", "reduce size is positive", "reduce_size_positive"),
        _spec("reduce.v1.0", "REDUCE_GROUP_BOUNDED", "boundedness", "reduce storage never exceeds size", "reduce_group_bounded"),
        _spec("reduce.v1.0", "REDUCE_ONE_PER_GROUP", "safety", "reduce emits once per complete group", "reduce_one_per_group"),
    ),
    "window.v1.0": (
        _spec("window.v1.0", "WINDOW_SIZE_POSITIVE", "boundedness", "window size is positive", "window_size_positive"),
        _spec("window.v1.0", "WINDOW_BOUNDED", "boundedness", "window storage never exceeds size", "window_bounded"),
        _spec("window.v1.0", "WINDOW_ORDERED", "safety", "window tuple preserves input order", "window_ordered"),
    ),
    "route.v1.0": (
        _spec("route.v1.0", "ROUTE_EXCLUSIVE", "safety", "route emits on exactly one selected branch", "route_exclusive"),
        _spec("route.v1.0", "ROUTE_PRESERVES_BRANCH_ORDER", "safety", "route preserves order within each branch", "route_preserves_branch_order"),
        _spec("route.v1.0", "ROUTE_PREDICATE_PURITY", "assumption", "route predicate is pure", None, severity="assume"),
    ),
    "map.v0.1": (
        _spec("map.v0.1", "MAP_CONSUMES_ONE", "safety", "each map firing consumes exactly one input token", "map_consumes_one"),
        _spec("map.v0.1", "MAP_PRODUCES_ONE", "safety", "each accepted input token produces exactly one output token", "map_produces_one"),
        _spec("map.v0.1", "MAP_PRESERVES_ORDER", "safety", "map preserves input token order on its output stream", "map_preserves_order"),
        _spec("map.v0.1", "MAP_BACKPRESSURE", "boundedness", "map does not accept input when its output cannot accept", "map_backpressure"),
        _spec("map.v0.1", "MAP_FUNCTION_PURITY", "assumption", "the mapped function is pure", None, severity="assume"),
    ),
    "filter.v0.1": (
        _spec("filter.v0.1", "FILTER_CONSUMES_ONE", "safety", "each filter firing consumes exactly one input token", "filter_consumes_one"),
        _spec("filter.v0.1", "FILTER_PRODUCES_ZERO_OR_ONE", "safety", "each filter firing produces zero or one output token", "filter_produces_zero_or_one"),
        _spec("filter.v0.1", "FILTER_OUTPUT_IMPLIES_INPUT", "safety", "every filter output corresponds to a consumed input token", "filter_output_implies_input"),
        _spec("filter.v0.1", "FILTER_PRESERVES_PASS_ORDER", "safety", "filter preserves the order of passing tokens", "filter_preserves_pass_order"),
        _spec("filter.v0.1", "FILTER_BACKPRESSURE_ON_PASS", "boundedness", "passing tokens respect downstream backpressure", "filter_backpressure_on_pass"),
        _spec("filter.v0.1", "FILTER_PREDICATE_PURITY", "assumption", "the filter predicate is pure", None, severity="assume"),
    ),
    "buffer.v0.1": (
        _spec("buffer.v0.1", "BUFFER_CAPACITY_POSITIVE", "boundedness", "buffer depth is a positive compile-time capacity", "buffer_capacity_positive"),
        _spec("buffer.v0.1", "BUFFER_OCCUPANCY_BOUNDED", "boundedness", "buffer occupancy never exceeds its declared depth", "buffer_occupancy_bounded"),
        _spec("buffer.v0.1", "BUFFER_NO_ENQUEUE_WHEN_FULL", "safety", "buffer never accepts input when full", "buffer_no_enqueue_when_full"),
        _spec("buffer.v0.1", "BUFFER_NO_DEQUEUE_WHEN_EMPTY", "safety", "buffer never emits output when empty", "buffer_no_dequeue_when_empty"),
        _spec("buffer.v0.1", "BUFFER_FIFO_ORDER", "safety", "buffer emits tokens in FIFO order", "buffer_fifo_order"),
        _spec("buffer.v0.1", "BUFFER_BACKPRESSURE_WHEN_FULL", "boundedness", "a full buffer backpressures its input", "buffer_backpressure_when_full"),
    ),
    "join.v0.1": (
        _spec("join.v0.1", "JOIN_ARITY_AT_LEAST_TWO", "safety", "join has at least two input streams", "join_arity_at_least_two"),
        _spec("join.v0.1", "JOIN_CONSUMES_ALL_INPUTS", "safety", "each join firing consumes one token from every input", "join_consumes_all_inputs"),
        _spec("join.v0.1", "JOIN_PRODUCES_ONE_TUPLE", "safety", "each join firing produces exactly one tuple token", "join_produces_one_tuple"),
        _spec("join.v0.1", "JOIN_NO_EARLY_OUTPUT", "safety", "join output cannot occur before every input is present", "join_no_early_output"),
        _spec("join.v0.1", "JOIN_PRESERVES_INPUT_ORDER", "safety", "join preserves per-input token order", "join_preserves_input_order"),
        _spec("join.v0.1", "JOIN_BACKPRESSURE", "boundedness", "join respects downstream backpressure", "join_backpressure"),
    ),
    "fork.v0.3": (
        _spec("fork.v0.3", "FORK_DUPLICATES_EXACTLY_ONCE", "safety", "each fork input is emitted once on each fork output", "fork_duplicates_exactly_once"),
        _spec("fork.v0.3", "FORK_WAITS_FOR_ALL_OUTPUTS", "safety", "fork waits for all outputs before consuming the input", "fork_waits_for_all_outputs"),
        _spec("fork.v0.3", "FORK_NO_EARLY_ACK", "safety", "fork cannot acknowledge input before output transfers are represented", "fork_no_early_ack"),
        _spec("fork.v0.3", "FORK_PRESERVES_ORDER", "safety", "fork preserves input order on both outputs", "fork_preserves_order"),
    ),
    "drop.v0.3": (
        _spec("drop.v0.3", "DROP_CONSUMES_EXPLICITLY", "safety", "drop consumes input tokens only at an explicit drop node", "drop_consumes_explicitly"),
        _spec("drop.v0.3", "DROP_NO_OUTPUT", "safety", "drop emits no output tokens", "drop_no_output"),
        _spec("drop.v0.3", "DROP_ACKS_ONLY_VALID_INPUT", "safety", "drop acknowledges only valid input tokens", "drop_acks_only_valid_input"),
    ),
    "merge.v0.3": (
        _spec("merge.v0.3", "MERGE_OUTPUT_FROM_VALID_INPUT", "safety", "each merge output comes from exactly one valid input", "merge_output_from_valid_input"),
        _spec("merge.v0.3", "MERGE_NO_TOKEN_DUPLICATION", "safety", "merge does not duplicate input tokens", "merge_no_token_duplication"),
        _spec("merge.v0.3", "MERGE_PRESERVES_PER_INPUT_ORDER", "safety", "merge preserves order within each input stream", "merge_preserves_per_input_order"),
        _spec("merge.v0.3", "MERGE_POLICY_DECLARED", "assumption", "merge has an explicit policy", "merge_policy_declared", severity="assume"),
        _spec("merge.v0.3", "MERGE_FAIRNESS_ASSUMPTION", "fairness", "fair merge assumes eventually fair selection under contention", "merge_fairness_assumption", severity="assume"),
    ),
    "map_effect.v0.6": (
        _spec("map_effect.v0.6", "EFFECT_NOT_ALLOWED_IN_PURE_MAP", "safety", "effectful calls are explicit map_effect operations, never pure map work", "effect_not_allowed_in_pure_map", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.11 bounded effect/service discipline harness plus graph metadata checks"),
    ),
    "service_call.v0.6": (
        _spec("service_call.v0.6", "SERVICE_CALL_CONSUMES_ONE", "safety", "each service call consumes exactly one request token", "service_call_consumes_one", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.11 bounded effect/service discipline harness"),
        _spec("service_call.v0.6", "SERVICE_CALL_PRODUCES_ONE_RESPONSE", "safety", "each service call produces exactly one response token", "service_call_produces_one_response", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.11 bounded effect/service discipline harness"),
        _spec("service_call.v0.6", "SERVICE_CALLS_TO_SAME_INSTANCE_ARE_ORDERED", "safety", "calls to the same service instance share one ordering domain", "service_calls_to_same_instance_are_ordered", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.11 bounded effect/service discipline harness and static ordering-domain metadata"),
    ),
    "counter.inc.v0.6": (
        _spec("counter.inc.v0.6", "COUNTER_STATE_UPDATES_IN_ORDER", "safety", "counter state is updated in accepted request order", "counter_state_updates_in_order"),
        _spec("counter.inc.v0.6", "COUNTER_RESPONSE_MATCHES_UPDATED_STATE", "safety", "counter response equals the state after applying the delta", "counter_response_matches_updated_state"),
    ),
    "speculative_tag.v0.7": (
        _spec("speculative_tag.v0.7", "SPECULATIVE_VALUE_CANNOT_WRITE_ARCH_STATE", "safety", "speculative values cannot mutate architectural state", "speculative_value_cannot_write_arch_state", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.11 bounded effect/service discipline harness and committed-write graph invariant"),
    ),
    "commit_in_order.v0.7": (
        _spec("commit_in_order.v0.7", "COMMIT_CONSUMES_SPECULATIVE", "safety", "commit_in_order consumes only Speculative<T> values", "commit_consumes_speculative", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.7 bounded commit-discipline harness"),
        _spec("commit_in_order.v0.7", "COMMIT_PRODUCES_COMMITTED", "safety", "commit_in_order produces Committed<T> values", "commit_produces_committed", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.7 bounded commit-discipline harness"),
        _spec("commit_in_order.v0.7", "COMMIT_PRESERVES_ORDER", "safety", "commit_in_order preserves input stream order", "commit_preserves_order", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.7 bounded commit-discipline harness over a small sequence domain"),
    ),
    "regfile.read.v0.7": (
        _spec("regfile.read.v0.7", "REGFILE_READ_RETURNS_CURRENT_COMMITTED_STATE", "safety", "RegFile.read returns the current committed register value", "regfile_read_returns_current_committed_state", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded RegFile service harness"),
        _spec("regfile.read.v0.7", "REGFILE_SERVICE_CALLS_ARE_ORDERED", "safety", "RegFile service calls share one ordering domain per instance", "regfile_service_calls_are_ordered", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded single-instance RegFile service harness"),
    ),
    "regfile.write.v0.7": (
        _spec("regfile.write.v0.7", "REGFILE_WRITE_REQUIRES_COMMITTED_VALUE", "safety", "RegFile.write accepts only Committed<UInt<32>> values", "regfile_write_requires_committed_value", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded RegFile service harness"),
        _spec("regfile.write.v0.7", "REGFILE_WRITE_UPDATES_ARCH_STATE_IN_ORDER", "safety", "RegFile.write updates architectural state in accepted request order", "regfile_write_updates_arch_state_in_order", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded RegFile service harness"),
        _spec("regfile.write.v0.7", "REGFILE_SERVICE_CALLS_ARE_ORDERED", "safety", "RegFile service calls share one ordering domain per instance", "regfile_service_calls_are_ordered", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded single-instance RegFile service harness"),
    ),
    "memory.read.v2.1": (
        _spec("memory.read.v2.1", "MEMORY_READ_RETURNS_CURRENT_STATE", "safety", "MemoryService.read returns the current ordered memory word", "memory_read_returns_current_state", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded MemoryService harness"),
        _spec("memory.read.v2.1", "MEMORY_SERVICE_CALLS_ARE_ORDERED", "safety", "MemoryService calls share one ordering domain per instance", "memory_service_calls_are_ordered", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded single-instance MemoryService harness"),
        _spec("memory.read.v2.1", "MEMORY_ADDRESS_ALIGNED", "safety", "MemoryService addresses are 4-byte aligned UInt<32> values", "memory_address_aligned", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded MemoryService harness under aligned request assumptions"),
    ),
    "memory.write.v2.1": (
        _spec("memory.write.v2.1", "MEMORY_WRITE_REQUIRES_COMMITTED", "safety", "MemoryService.write accepts only Committed<UInt<32>> values", "memory_write_requires_committed", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded MemoryService harness"),
        _spec("memory.write.v2.1", "MEMORY_WRITE_UPDATES_STATE_IN_ORDER", "safety", "MemoryService.write updates addressed state in accepted request order", "memory_write_updates_state_in_order", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded MemoryService harness"),
        _spec("memory.write.v2.1", "MEMORY_SERVICE_CALLS_ARE_ORDERED", "safety", "MemoryService calls share one ordering domain per instance", "memory_service_calls_are_ordered", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded single-instance MemoryService harness"),
        _spec("memory.write.v2.1", "MEMORY_ADDRESS_ALIGNED", "safety", "MemoryService addresses are 4-byte aligned UInt<32> values", "memory_address_aligned", formal_status="checked", expected_harness="node", formal_reason="checked by the v2.6 bounded MemoryService harness under aligned request assumptions"),
    ),
    "decode.v0.8": (
        _spec("decode.v0.8", "DECODE_PRODUCES_ONE_DECODED_INSTR", "safety", "decode produces exactly one DecodedInstr token per Instr token", "decode_produces_one_decoded_instr"),
        _spec("decode.v0.8", "PIPELINE_PRESERVES_INSTRUCTION_ORDER", "safety", "pipeline stage preserves instruction token order", "pipeline_preserves_instruction_order"),
    ),
    "read_operands.v0.8": (
        _spec("read_operands.v0.8", "READ_OPERANDS_CONSUMES_DECODED_INSTR", "safety", "operand read consumes exactly one DecodedInstr token", "read_operands_consumes_decoded_instr"),
        _spec("read_operands.v0.8", "READ_OPERANDS_RETURNS_CURRENT_COMMITTED_REGS", "safety", "operand read observes current committed RegFile state", "read_operands_returns_current_committed_regs", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.11 bounded effect/service discipline harness and v2.6 RegFile service harness abstraction"),
        _spec("read_operands.v0.8", "PIPELINE_PRESERVES_INSTRUCTION_ORDER", "safety", "pipeline stage preserves instruction token order", "pipeline_preserves_instruction_order"),
    ),
    "execute_alu.v0.8": (
        _spec("execute_alu.v0.8", "EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT", "safety", "ALU execution produces one ExecResult token per Operands token", "execute_alu_produces_one_exec_result"),
        _spec("execute_alu.v0.8", "EXEC_RESULT_IS_SPECULATIVE_BEFORE_COMMIT", "safety", "execution results must pass through speculative tagging before commit", "exec_result_is_speculative_before_commit"),
        _spec("execute_alu.v0.8", "PIPELINE_WRITEBACK_REQUIRES_COMMITTED", "safety", "pipeline writeback is allowed only after commit", "pipeline_writeback_requires_committed", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.7 bounded commit/writeback harness; full pipeline proof is deferred"),
        _spec("execute_alu.v0.8", "PIPELINE_PRESERVES_INSTRUCTION_ORDER", "safety", "pipeline stage preserves instruction token order", "pipeline_preserves_instruction_order"),
        _spec("execute_alu.v0.8", "MINIPIPE_FINAL_STATE_MATCHES_SEQUENTIAL_SEMANTICS", "safety", "minipipe final state matches the sequential reference interpreter", "minipipe_final_state_matches_sequential_semantics", severity="report_only"),
    ),
    "testcpu.decode.v1.9": (
        _spec("testcpu.decode.v1.9", "TESTCPU_DECODE_ONE", "safety", "each TestCPU instruction token decodes to one decoded instruction token", "testcpu_decode_one", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.8 bounded pipeline invariant harness"),
    ),
    "testcpu.read_operands.v1.9": (
        _spec("testcpu.read_operands.v1.9", "TESTCPU_READ_OPERANDS_CURRENT_COMMITTED_STATE", "safety", "TestCPU operand read observes current committed RegFile state", "testcpu_read_operands_current_committed_state", severity="report_only", formal_reason="checked by ordered abstract simulation and reference comparison, not asserted in SVA"),
    ),
    "testcpu.execute_alu.v1.9": (
        _spec("testcpu.execute_alu.v1.9", "TESTCPU_EXECUTE_ALU_MATCHES_ISA", "safety", "TestCPU ALU results match the documented ISA semantics", "testcpu_execute_alu_matches_isa", formal_status="checked", expected_harness="graph", formal_reason="checked for bounded ALU op cases by the v2.8 pipeline invariant harness; load/store/control-flow reference matching remains simulation-level"),
    ),
    "testcpu.control_flow.v2.3": (
        _spec("testcpu.control_flow.v2.3", "BRANCH_DECISION_MATCHES_OPERANDS", "safety", "TestCPU Beq/Bne decisions match the committed source operand values", "branch_decision_matches_operands", severity="report_only", formal_reason="checked by simulator/reference PC traces; a pipeline-level SVA PC harness is deferred"),
        _spec("testcpu.control_flow.v2.3", "PC_UPDATES_MATCH_REFERENCE", "safety", "TestCPU PC updates match the sequential reference interpreter", "pc_updates_match_reference", severity="report_only", formal_reason="simulation/reference-level obligation; full control-flow SVA proof is deferred"),
        _spec("testcpu.control_flow.v2.3", "INVALID_BRANCH_TARGET_REJECTED", "safety", "Jump and branch targets must be valid instruction indices or the one-past-end halt index", "invalid_branch_target_rejected", severity="report_only", formal_reason="enforced by reference/simulator validation, not by formal"),
        _spec("testcpu.control_flow.v2.3", "MAX_STEPS_PREVENTS_INFINITE_LOOP", "boundedness", "max_steps bounds nonterminating TestCPU control-flow simulations", "max_steps_prevents_infinite_loop", severity="report_only", formal_reason="bounded simulation policy; not an HDL safety assertion"),
    ),
    "testcpu.tiny_riscv.v2.5": (
        _spec("testcpu.tiny_riscv.v2.5", "TINY_RISCV_STRUCTURED_TOKEN_MAPPING", "safety", "structured tiny RISC-V-like tokens map to documented TestCPU operations", "tiny_riscv_structured_token_mapping", severity="report_only", formal_reason="checked by the reference decoder and simulator traces; binary decoder formalization is deferred"),
        _spec("testcpu.tiny_riscv.v2.5", "TINY_RISCV_REFERENCE_MATCH", "safety", "tiny RISC-V-like final RegFile and MemoryService state matches the sequential reference", "tiny_riscv_reference_match", severity="report_only", formal_reason="simulation/reference-level obligation; full ISA SVA proof is deferred"),
        _spec("testcpu.tiny_riscv.v2.5", "TINY_RISCV_BINARY_ENCODING_DEFERRED", "assumption", "v2.5 uses structured instruction tokens and does not claim binary RISC-V decoding", "tiny_riscv_binary_encoding_deferred", severity="report_only", formal_reason="documentation/reporting obligation; no binary encoder or decoder is present"),
    ),
    "testcpu.flush_rollback.v2.4": (
        _spec("testcpu.flush_rollback.v2.4", "CANCELED_TOKEN_CANNOT_COMMIT", "safety", "canceled speculative TestCPU tokens cannot pass the commit boundary", "canceled_token_cannot_commit", severity="report_only", formal_reason="enforced by simulator value-state checks; a pipeline-level SVA flush harness is deferred"),
        _spec("testcpu.flush_rollback.v2.4", "COMMITTED_TOKEN_CANNOT_ROLLBACK", "safety", "committed TestCPU values cannot be rolled back by a later flush", "committed_token_cannot_rollback", severity="report_only", formal_reason="checked by flush trace validation and simulator reference comparison, not formal"),
        _spec("testcpu.flush_rollback.v2.4", "FLUSH_REACHES_SPECULATIVE_TOKENS", "safety", "branch-generated flush events cancel wrong-path speculative tokens in the bounded model", "flush_reaches_speculative_tokens", severity="report_only", formal_reason="checked by canceled-token traces; hardware broadcast/reachability proof is deferred"),
        _spec("testcpu.flush_rollback.v2.4", "ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT", "safety", "RegFile and MemoryService state change only after the explicit commit boundary", "arch_state_only_changes_after_commit", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.7 bounded commit/writeback harness; branch/flush reachability remains report-only"),
    ),
    "testcpu.commit.v1.9": (
        _spec("testcpu.commit.v1.9", "TESTCPU_RESULT_SPECULATIVE_BEFORE_COMMIT", "safety", "TestCPU execution results are speculative before commit", "testcpu_result_speculative_before_commit", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.8 bounded pipeline invariant harness and v2.7 commit harness"),
    ),
    "testcpu.writeback.v1.9": (
        _spec("testcpu.writeback.v1.9", "TESTCPU_WRITEBACK_REQUIRES_COMMITTED", "safety", "TestCPU RegFile writeback accepts only committed execution results", "testcpu_writeback_requires_committed", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.7 bounded commit/writeback harness"),
        _spec("testcpu.writeback.v1.9", "TESTCPU_FINAL_STATE_MATCHES_REFERENCE", "safety", "TestCPU final RegFile state matches the sequential reference interpreter", "testcpu_final_state_matches_reference", severity="report_only", formal_reason="simulation/reference-level obligation; full SVA proof is deferred"),
    ),
    "testcpu.load_store.v2.2": (
        _spec("testcpu.load_store.v2.2", "LOAD_READS_MEMORY_BEFORE_WRITEBACK", "safety", "Load reads MemoryService state before committed RegFile writeback", "load_reads_memory_before_writeback", severity="report_only", formal_reason="checked by simulator/reference traces; pipeline-level SVA is deferred"),
        _spec("testcpu.load_store.v2.2", "EFFECTIVE_ADDRESS_IS_ALIGNED", "safety", "Load/Store effective addresses are 4-byte aligned UInt<32> values", "effective_address_is_aligned", severity="report_only", formal_reason="enforced by reference/simulator address validation, not by a formal service harness"),
        _spec("testcpu.load_store.v2.2", "LOAD_STORE_REFERENCE_MATCH", "safety", "TestCPU Load/Store final state matches the sequential reference", "load_store_reference_match", severity="report_only", formal_reason="simulation/reference-level obligation; full SVA proof is deferred"),
    ),
    "testcpu.load_store_writeback.v2.2": (
        _spec("testcpu.load_store_writeback.v2.2", "STORE_REQUIRES_COMMITTED_VALUE", "safety", "Store writes MemoryService state only after the commit boundary", "store_requires_committed_value", formal_status="checked", expected_harness="graph", formal_reason="checked by the v2.7 bounded commit/writeback harness and v2.6 MemoryService committed-write harness"),
        _spec("testcpu.load_store_writeback.v2.2", "MEMORY_STATE_MATCHES_REFERENCE", "safety", "final MemoryService state matches the sequential reference interpreter", "memory_state_matches_reference", severity="report_only", formal_reason="simulation/reference-level obligation; full SVA proof is deferred"),
    ),
}


def semantics_for_node(node: Node) -> OperatorSemantics | None:
    semantics_id = node.metadata.get("semantics")
    if isinstance(semantics_id, str) and semantics_id in OPERATOR_SEMANTICS:
        return OPERATOR_SEMANTICS[semantics_id]

    if node.kind == "Map":
        return OPERATOR_SEMANTICS["map.v0.1"]
    if node.kind == "Filter":
        return OPERATOR_SEMANTICS["filter.v0.1"]
    if node.kind == "Buffer":
        return OPERATOR_SEMANTICS["buffer.v0.1"]
    if node.kind.startswith("Join"):
        return OPERATOR_SEMANTICS["join.v0.1"]
    if node.kind == "Fork":
        return OPERATOR_SEMANTICS["fork.v0.3"]
    if node.kind == "Drop":
        return OPERATOR_SEMANTICS["drop.v0.3"]
    if node.kind == "Merge":
        return OPERATOR_SEMANTICS["merge.v0.3"]
    if node.kind == "SpeculativeTag":
        return OPERATOR_SEMANTICS["speculative_tag.v0.7"]
    if node.kind == "Commit":
        return OPERATOR_SEMANTICS["commit_in_order.v0.7"]
    if node.kind == "Decode":
        return OPERATOR_SEMANTICS["decode.v0.8"]
    if node.kind == "ReadOperands":
        return OPERATOR_SEMANTICS["read_operands.v0.8"]
    if node.kind == "ExecuteAlu":
        return OPERATOR_SEMANTICS["execute_alu.v0.8"]
    if node.kind == "ServiceCall":
        if node.metadata.get("service_type") == "Counter" and node.metadata.get("method") == "inc":
            return OPERATOR_SEMANTICS["counter.inc.v0.6"]
        if node.metadata.get("service_type") == "RegFile" and node.metadata.get("method") == "read":
            return OPERATOR_SEMANTICS["regfile.read.v0.7"]
        if node.metadata.get("service_type") == "RegFile" and node.metadata.get("method") == "write":
            return OPERATOR_SEMANTICS["regfile.write.v0.7"]
        if node.metadata.get("service_type") == "MemoryService" and node.metadata.get("method") == "read":
            return OPERATOR_SEMANTICS["memory.read.v2.1"]
        if node.metadata.get("service_type") == "MemoryService" and node.metadata.get("method") == "write":
            return OPERATOR_SEMANTICS["memory.write.v2.1"]
        return OPERATOR_SEMANTICS["service_call.v0.6"]
    if node.kind == "MapEffect":
        return OPERATOR_SEMANTICS["map_effect.v0.6"]
    return None


def semantics_for_node_all(node: Node) -> tuple[OperatorSemantics, ...]:
    semantic_versions = node.metadata.get("semantic_versions")
    versions: list[str] = []
    if isinstance(semantic_versions, list):
        versions.extend(
            version
            for version in semantic_versions
            if isinstance(version, str) and version in OPERATOR_SEMANTICS
        )

    primary = semantics_for_node(node)
    if primary is not None and primary.id not in versions:
        versions.append(primary.id)

    return tuple(OPERATOR_SEMANTICS[version] for version in versions)


def obligation_names_for_node(node: Node) -> tuple[str, ...]:
    semantics_items = semantics_for_node_all(node)
    if not semantics_items:
        return ()

    names: list[str] = []
    for semantics in semantics_items:
        for obligation in semantics.obligations:
            if obligation not in names:
                names.append(obligation)
        if semantics.id == "merge.v0.3" and node.metadata.get("policy") == "Fair":
            if "MERGE_FAIRNESS_ASSUMPTION" not in names:
                names.append("MERGE_FAIRNESS_ASSUMPTION")
    return tuple(names)
