from __future__ import annotations

import itertools
import unittest

from trama.core_semantics import ChannelState, SemanticToken, drop_step, filter_step, fork_step, join_step, linear_transition_holds, map_step, merge_arrival_counterexamples, merge_policy_counterexample, merge_step, service_step


class CoreSemanticsTests(unittest.TestCase):
    def test_exhaustive_primitive_steps_preserve_declared_linearity(self) -> None:
        tokens = [SemanticToken.fresh(f"t{value}", value) for value in range(8)]
        transitions = []
        for token in tokens:
            transitions.extend([map_step(token, lambda value: value + 1), filter_step(token, lambda value: value % 2 == 0), drop_step(token), fork_step(token), service_step(token, 10, "add", token.value)[0]])
        transitions.extend(join_step(pair) for pair in itertools.combinations(tokens, 2))
        transitions.extend(merge_step(left, right, policy) for left, right in itertools.product(tokens, repeat=2) for policy in ("PriorityLeft", "PriorityRight", "Fair"))
        self.assertTrue(all(linear_transition_holds(item) for item in transitions))

    def test_service_state_is_ordered_and_observable(self) -> None:
        token = SemanticToken.fresh("effect", None)
        first, state = service_step(token, 0, "add", 3)
        second, state = service_step(first.produced[0], state, "add", 4)
        self.assertEqual(state, 7)
        self.assertEqual(second.produced[0].value, 7)
        self.assertTrue(linear_transition_holds(first))

    def test_merge_requires_a_declared_policy(self) -> None:
        token = SemanticToken.fresh("t", 1)
        with self.assertRaisesRegex(ValueError, "undeclared"):
            merge_step(token, token, "Random")

    def test_merge_policies_have_an_observable_counterexample(self) -> None:
        self.assertTrue(merge_policy_counterexample()["observable_difference"])
        counterexamples = merge_arrival_counterexamples()
        self.assertEqual(set(counterexamples), {"PriorityLeft", "PriorityRight", "Fair"})
        for policy, events in counterexamples.items():
            with self.subTest(policy=policy):
                self.assertEqual(events["left_arrives_first"], (1, 2))
                self.assertEqual(events["right_arrives_first"], (2, 1))

    def test_bounded_channel_is_fifo_and_backpressures_when_full(self) -> None:
        first = SemanticToken.fresh("a", 1)
        second = SemanticToken.fresh("b", 2)
        full = ChannelState(2).enqueue(first).enqueue(second)
        with self.assertRaisesRegex(ValueError, "backpressure"):
            full.enqueue(SemanticToken.fresh("c", 3))
        observed_first, state = full.dequeue()
        observed_second, state = state.dequeue()
        self.assertEqual((observed_first, observed_second), (first, second))
        self.assertEqual(state.tokens, ())
