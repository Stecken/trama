from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class SemanticToken:
    token_id: str
    value: Any
    roots: tuple[str, ...]

    @classmethod
    def fresh(cls, token_id: str, value: Any) -> "SemanticToken":
        return cls(token_id, value, (token_id,))


@dataclass(frozen=True)
class PrimitiveTransition:
    operator: str
    consumed: tuple[SemanticToken, ...]
    produced: tuple[SemanticToken, ...]
    explicit_discard: bool = False
    explicit_duplication: bool = False
    arbitration_choice: int | None = None


@dataclass(frozen=True)
class ChannelState:
    capacity: int
    tokens: tuple[SemanticToken, ...] = ()

    def enqueue(self, token: SemanticToken) -> "ChannelState":
        if self.capacity < 1:
            raise ValueError("channel capacity must be positive")
        if len(self.tokens) >= self.capacity:
            raise ValueError("channel backpressure: capacity is full")
        return ChannelState(self.capacity, (*self.tokens, token))

    def dequeue(self) -> tuple[SemanticToken, "ChannelState"]:
        if not self.tokens:
            raise ValueError("channel is empty")
        return self.tokens[0], ChannelState(self.capacity, self.tokens[1:])


@dataclass(frozen=True)
class OperatorTypeRule:
    operator: str
    consumed_types: tuple[str, ...]
    produced_types: tuple[str, ...]


def derive_type_rule(
    transition: PrimitiveTransition,
    consumed_types: tuple[str, ...],
    *,
    transformed_type: str | None = None,
) -> OperatorTypeRule:
    if len(consumed_types) != len(transition.consumed):
        raise ValueError("one consumed type is required for every consumed token")
    operator = transition.operator
    if operator == "map":
        if len(consumed_types) != 1 or transformed_type is None:
            raise ValueError("map typing requires one input and a transformed type")
        produced = (transformed_type,)
    elif operator == "filter":
        produced = consumed_types if transition.produced else ()
    elif operator == "drop":
        produced = ()
    elif operator == "fork":
        if len(consumed_types) != 1:
            raise ValueError("fork typing requires one input")
        produced = (consumed_types[0], consumed_types[0])
    elif operator == "join":
        if len(consumed_types) < 2:
            raise ValueError("join typing requires at least two inputs")
        produced = ("(" + ", ".join(consumed_types) + ")",)
    elif operator == "merge":
        if len(set(consumed_types)) != 1:
            raise ValueError("merge typing requires equal input types")
        produced = (consumed_types[0],)
    elif operator == "service":
        if len(consumed_types) != 1 or transformed_type is None:
            raise ValueError("service typing requires a declared response type")
        produced = (transformed_type,)
    else:
        raise ValueError(f"no executable type rule for {operator}")
    if len(produced) != len(transition.produced):
        raise ValueError("type rule output arity does not match semantic transition")
    return OperatorTypeRule(operator, consumed_types, produced)


def type_preservation_holds(
    transition: PrimitiveTransition,
    consumed_types: tuple[str, ...],
    produced_types: tuple[str, ...],
    *,
    transformed_type: str | None = None,
) -> bool:
    try:
        rule = derive_type_rule(
            transition,
            consumed_types,
            transformed_type=transformed_type,
        )
    except ValueError:
        return False
    return rule.produced_types == produced_types


def map_step(token: SemanticToken, function: Callable[[Any], Any]) -> PrimitiveTransition:
    return PrimitiveTransition("map", (token,), (SemanticToken(token.token_id, function(token.value), token.roots),))


def filter_step(token: SemanticToken, predicate: Callable[[Any], bool]) -> PrimitiveTransition:
    if predicate(token.value):
        return PrimitiveTransition("filter", (token,), (token,))
    return PrimitiveTransition("filter", (token,), (), explicit_discard=True)


def drop_step(token: SemanticToken) -> PrimitiveTransition:
    return PrimitiveTransition("drop", (token,), (), explicit_discard=True)


def fork_step(token: SemanticToken) -> PrimitiveTransition:
    left = SemanticToken(f"{token.token_id}/0", token.value, token.roots)
    right = SemanticToken(f"{token.token_id}/1", token.value, token.roots)
    return PrimitiveTransition("fork", (token,), (left, right), explicit_duplication=True)


def join_step(tokens: tuple[SemanticToken, ...]) -> PrimitiveTransition:
    if len(tokens) < 2:
        raise ValueError("join requires at least two tokens")
    roots = tuple(root for token in tokens for root in token.roots)
    joined = SemanticToken("join(" + ",".join(token.token_id for token in tokens) + ")", tuple(token.value for token in tokens), roots)
    return PrimitiveTransition("join", tokens, (joined,))


def merge_step(left: SemanticToken | None, right: SemanticToken | None, policy: str, fair_turn: int = 0) -> PrimitiveTransition:
    available = [index for index, token in enumerate((left, right)) if token is not None]
    if not available:
        raise ValueError("merge requires an available token")
    if policy == "PriorityLeft":
        choice = 0 if left is not None else 1
    elif policy == "PriorityRight":
        choice = 1 if right is not None else 0
    elif policy == "Fair":
        choice = fair_turn if fair_turn in available else available[0]
    else:
        raise ValueError(f"undeclared merge policy: {policy}")
    selected = (left, right)[choice]
    assert selected is not None
    return PrimitiveTransition("merge", (selected,), (selected,), arbitration_choice=choice)


def service_step(token: SemanticToken, state: int, method: str, argument: int = 0) -> tuple[PrimitiveTransition, int]:
    if method == "read":
        value, state_after = state, state
    elif method == "add":
        state_after = state + argument
        value = state_after
    else:
        raise ValueError(f"unknown executable service method: {method}")
    response = SemanticToken(token.token_id, value, token.roots)
    return PrimitiveTransition("service", (token,), (response,)), state_after


def linear_transition_holds(transition: PrimitiveTransition) -> bool:
    consumed_roots = sorted(root for token in transition.consumed for root in token.roots)
    produced_roots = sorted(root for token in transition.produced for root in token.roots)
    if transition.explicit_discard:
        return not transition.produced and bool(transition.consumed)
    if transition.explicit_duplication:
        return len(transition.consumed) == 1 and len(transition.produced) == 2 and all(sorted(token.roots) == consumed_roots for token in transition.produced)
    return consumed_roots == produced_roots


def merge_policy_counterexample() -> dict[str, Any]:
    left = SemanticToken.fresh("left", 1)
    right = SemanticToken.fresh("right", 2)
    left_choice = merge_step(left, right, "PriorityLeft").produced[0].value
    right_choice = merge_step(left, right, "PriorityRight").produced[0].value
    return {"inputs": [1, 2], "priority_left": left_choice, "priority_right": right_choice, "observable_difference": left_choice != right_choice}


def merge_arrival_counterexamples() -> dict[str, dict[str, tuple[Any, ...]]]:
    """Two complete executions with the same per-input streams and policy."""
    left = SemanticToken.fresh("left", 1)
    right = SemanticToken.fresh("right", 2)
    return {
        policy: {
            "left_arrives_first": (
                merge_step(left, None, policy).produced[0].value,
                merge_step(None, right, policy).produced[0].value,
            ),
            "right_arrives_first": (
                merge_step(None, right, policy).produced[0].value,
                merge_step(left, None, policy).produced[0].value,
            ),
        }
        for policy in ("PriorityLeft", "PriorityRight", "Fair")
    }
