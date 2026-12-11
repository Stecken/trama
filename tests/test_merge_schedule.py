import unittest

from trama.hdl_sim import compare_fixture_trace, normalize_tnet_observables
from trama.lower import lower_program
from trama.merge_schedule import find_merge_schedule
from trama.parser import parse_program
from trama.simulator import _initial_state, _is_quiesced, _try_fire_node, simulate_tnet


class MergeScheduleTests(unittest.TestCase):
    def test_alternative_witness_replays_the_actual_firings(self):
        graph = lower_program(parse_program("""
            fn trial(a: Stream<UInt<8>>, b: Stream<UInt<8>>) -> Stream<UInt<8>> {
              merge(a, b, policy=PriorityLeft)
            }"""), entry="trial")
        fixture = {"a": [1, 2], "b": [3, 4]}
        reference = normalize_tnet_observables(simulate_tnet(graph, fixture))
        outputs = {"output": [3, 4, 1, 2]}
        self.assertNotEqual(reference["outputs"], outputs)
        result = compare_fixture_trace(graph, fixture, reference, reference | {"outputs": outputs})
        self.assertTrue(result["match"])
        state = _initial_state(graph, fixture)
        actors = {node.id: node for node in graph.nodes}
        for actor in result["merge_schedule"]["firings"]:
            self.assertTrue(_try_fire_node(graph, state, actors[actor], {}, {}))
            state.nodes[actor].firing_count += 1
        self.assertTrue(_is_quiesced(graph, state))
        self.assertEqual([token.value for token in state.outputs["output"]], outputs["output"])
        self.assertEqual(find_merge_schedule(graph, fixture, outputs, state_limit=1)["status"], "state_limit")
        for invalid in ([2, 1, 3, 4], [1, 1, 3, 4], [1, 2, 3]):
            with self.subTest(invalid=invalid):
                self.assertEqual(find_merge_schedule(graph, fixture, {"output": invalid})["status"], "unreachable")

    def test_atomic_fork_and_channel_capacity_constrain_the_merge(self):
        graph = lower_program(parse_program("""
            fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              let (a, b) = fork(input)
              merge(a, b, policy=PriorityLeft)
            }"""), entry="trial")
        fixture = {"input": [0, 1]}
        # This is a shuffle of the two input streams. With one slot per
        # arm, the fork cannot issue the second pair until both slots empty.
        outputs = {"output": [0, 1, 0, 1]}
        self.assertEqual(find_merge_schedule(graph, fixture, outputs)["status"], "unreachable")
        for channel in graph.channels:
            if channel.source.node == "fork_0":
                channel.capacity = 2
        self.assertEqual(find_merge_schedule(graph, fixture, outputs)["status"], "witness")
