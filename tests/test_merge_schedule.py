import unittest

from trama.hdl_sim import compare_fixture_trace, normalize_tnet_observables
from trama.emit import emit_systemverilog
from trama.components import component_instances_for_graph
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
        self.assertEqual(find_merge_schedule(graph, fixture, outputs, state_limit=1)["strategy"], "serial_merge_tree")
        for invalid in ([2, 1, 3, 4], [1, 1, 3, 4], [1, 2, 3]):
            with self.subTest(invalid=invalid):
                self.assertEqual(find_merge_schedule(graph, fixture, {"output": invalid})["status"], "unreachable")

    def test_tree_replays_long_traces_with_buffers_and_preserves_each_source(self):
        graph = lower_program(parse_program("""
            fn trial(a: Stream<UInt<16>>, b: Stream<UInt<16>>, c: Stream<UInt<16>>) -> Stream<UInt<16>> {
              let a2 = a |> buffer(depth=3)
              let ab = merge(a2, b, policy=Fair)
              merge(c, ab, policy=PriorityRight) |> buffer(depth=2)
            }"""), entry="trial")
        fixture = {name: list(range(start, start + 300)) for name, start in zip("abc", (0, 1000, 2000))}
        output = fixture["c"] + fixture["b"] + fixture["a"]
        witness = find_merge_schedule(graph, fixture, {"output": output}, state_limit=1)
        self.assertEqual(witness["status"], "witness")
        self.assertGreater(len(witness["firings"]), 4096)
        output[-2:] = reversed(output[-2:])
        self.assertEqual(find_merge_schedule(graph, fixture, {"output": output}, state_limit=1)["status"], "unreachable")

    def test_ambiguous_equal_heads_can_require_the_other_producer(self):
        graph = lower_program(parse_program("""
            fn trial(a: Stream<UInt<8>>, b: Stream<UInt<8>>) -> Stream<UInt<8>> {
              merge(a, b, policy=Fair)
            }"""), entry="trial")
        fixture = {"a": [1, 3], "b": [1, 2]}
        output = {"output": [1, 2, 1, 3]}
        witness = find_merge_schedule(graph, fixture, output)
        self.assertEqual(witness["status"], "witness")
        self.assertEqual(witness["strategy"], "merge_tree_prefixes")
        self.assertEqual(find_merge_schedule(graph, fixture, output, state_limit=1)["status"], "state_limit")
        impossible = find_merge_schedule(graph, fixture, {"output": [1, 2, 3, 1]})
        self.assertEqual(impossible["status"], "unreachable")
        self.assertEqual(impossible["strategy"], "merge_tree_prefixes")

    def test_merged_counter_checks_responses_and_state_in_the_same_schedule(self):
        graph = lower_program(parse_program("""
            fn trial(a: Stream<UInt<32>>, b: Stream<UInt<32>>, count: Counter) -> Stream<UInt<32>> {
              merge(a, b, policy=PriorityLeft) |> map_effect(fn x => count.inc(x))
            }"""), entry="trial")
        fixture = {"a": [1], "b": [9], "services": {"count": {"initial": 0xffffffff}}}
        reference = normalize_tnet_observables(simulate_tnet(graph, fixture))
        other = {"output": [8, 9]} if reference["outputs"]["output"][0] == 0 else {"output": [0, 9]}
        observed = reference | {"outputs": other}
        self.assertEqual(compare_fixture_trace(graph, fixture, reference, observed)["merge_schedule"]["status"], "witness")
        corrupted = observed | {"final_service_state": {"count": 8}}
        self.assertFalse(compare_fixture_trace(graph, fixture, reference, corrupted)["match"])
        self.assertFalse(compare_fixture_trace(graph, fixture, reference, observed | {"outputs": {"output": [1, 9]}})["match"])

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

    def test_adjacent_calls_share_one_accumulator_and_have_a_complete_schedule(self):
        graph = lower_program(parse_program("""
            fn trial(input: Stream<UInt<32>>, count: Counter) -> Stream<UInt<32>> {
              input |> map_effect(fn x => count.inc(x)) |> map_effect(fn x => count.inc(x))
                    |> map_effect(fn x => count.inc(x))
            }"""), entry="trial")
        counters = [i for i in component_instances_for_graph(graph) if i.component_type == "async_counter"]
        self.assertEqual(len(counters), 1)
        self.assertEqual(emit_systemverilog(graph).count("async_counter #(.CALLS(3))"), 1)
        fixture = {"input": [0xffffffff, 3, 5], "services": {"count": {"initial": 17}}}
        reference = normalize_tnet_observables(simulate_tnet(graph, fixture))
        observed = reference | {"outputs": {"output": [64, 268, 1092]}, "final_service_state": {"count": 1092}}
        self.assertEqual(compare_fixture_trace(graph, fixture, reference, observed)["merge_schedule"]["status"], "witness")
