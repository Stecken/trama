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
}


def _spec(
    semantic_version: str,
    obligation_id: str,
    obligation_kind: str,
    natural_language_description: str,
    simulator_check_name: str | None,
    severity: str = "assert",
) -> ObligationSpec:
    return ObligationSpec(
        semantic_version=semantic_version,
        obligation_id=obligation_id,
        obligation_kind=obligation_kind,
        natural_language_description=natural_language_description,
        simulator_check_name=simulator_check_name,
        sva_monitor_name=obligation_id,
        severity=severity,
    )


OBLIGATION_DETAILS: dict[str, tuple[ObligationSpec, ...]] = {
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
    return None


def obligation_names_for_node(node: Node) -> tuple[str, ...]:
    semantics = semantics_for_node(node)
    if semantics is None:
        return ()
    if semantics.id == "merge.v0.3" and node.metadata.get("policy") == "Fair":
        return semantics.obligations + ("MERGE_FAIRNESS_ASSUMPTION",)
    return semantics.obligations
