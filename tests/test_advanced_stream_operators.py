from __future__ import annotations

import unittest

from trama.lower import LoweringError, lower_program
from trama.parser import parse_program
from trama.simulator import simulate_tnet


def run(source: str, values: list[int]):
    graph = lower_program(parse_program(source), entry="pipeline")
    return graph, simulate_tnet(graph, {"input": values}, trace=True)


class AdvancedStreamOperatorTests(unittest.TestCase):
    def test_delay_prepends_initial_token(self) -> None:
        graph, result = run("fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> delay(init=0) }", [1, 2, 3])
        self.assertEqual(result.outputs["output"], [0, 1, 2, 3])
        self.assertEqual(next(node for node in graph.nodes if node.kind == "Delay").metadata["initial"], 0)

    def test_scan_emits_each_updated_state(self) -> None:
        _, result = run("fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> scan(init=0, fn=fn (state, value) => state + value) }", [1, 2, 3, 4])
        self.assertEqual(result.outputs["output"], [1, 3, 6, 10])

    def test_reduce_emits_non_overlapping_reductions(self) -> None:
        _, result = run("fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> reduce(size=3, fn=fn (left, right) => left + right) }", [1, 2, 3, 4, 5, 6])
        self.assertEqual(result.outputs["output"], [6, 15])
        self.assertTrue(result.quiesced)

    def test_window_emits_non_overlapping_tuples(self) -> None:
        _, result = run("fn pipeline(input: Stream<UInt<32>>) -> Stream<(UInt<32>, UInt<32>)> { input |> window(size=2) }", [1, 2, 3, 4])
        self.assertEqual(result.outputs["output"], [[1, 2], [3, 4]])

    def test_route_sends_each_token_to_exactly_one_branch(self) -> None:
        source = """
        fn pipeline(input: Stream<UInt<32>>) -> Stream<(UInt<32>, UInt<32>)> {
          let (even, odd) = route(input, fn x => x % 2 == 0)
          zip(even, odd)
        }
        """
        graph, result = run(source, [1, 2, 3, 4])
        self.assertEqual(result.outputs["output"], [[2, 1], [4, 3]])
        self.assertIn("Route", [node.kind for node in graph.nodes])

    def test_sizes_and_required_arguments_are_rejected(self) -> None:
        with self.assertRaisesRegex(LoweringError, "positive"):
            lower_program(parse_program("fn pipeline(input: Stream<UInt<8>>) -> Stream<UInt<8>> { input |> window(size=0) }"), entry="pipeline")
        with self.assertRaisesRegex(LoweringError, "missing required fn"):
            lower_program(parse_program("fn pipeline(input: Stream<UInt<8>>) -> Stream<UInt<8>> { input |> scan(init=0) }"), entry="pipeline")

    def test_feedback_has_explicit_state_and_static_transition_limit(self) -> None:
        source = "fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> feedback(init=10, limit=3, fn=fn (state, value) => state + value) }"
        graph, result = run(source, [1, 2, 3])
        self.assertEqual(result.outputs["output"], [11, 13, 16])
        node = next(node for node in graph.nodes if node.kind == "Feedback")
        self.assertEqual(node.metadata["limit"], 3)

    def test_feedback_refuses_unbounded_or_exhausted_execution(self) -> None:
        with self.assertRaisesRegex(LoweringError, "positive"):
            lower_program(parse_program("fn pipeline(input: Stream<UInt<8>>) -> Stream<UInt<8>> { input |> feedback(init=0, limit=0, fn=fn (s, x) => s + x) }"), entry="pipeline")
        _, result = run("fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> feedback(init=0, limit=2, fn=fn (s, x) => s + x) }", [1, 2, 3])
        self.assertTrue(result.stuck)
        self.assertEqual(result.outputs["output"], [1, 3])

    def test_bounded_iteration_is_compile_time_unrolled(self) -> None:
        source = "fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> iterate(count=4, fn=fn x => x + 2) }"
        graph, result = run(source, [1, 10])
        maps = [node for node in graph.nodes if node.kind == "Map"]
        self.assertEqual(result.outputs["output"], [9, 18])
        self.assertEqual(len(maps), 4)
        self.assertTrue(all(node.metadata["bounded_recursion"] for node in maps))

    def test_iteration_bound_is_enforced(self) -> None:
        with self.assertRaisesRegex(LoweringError, "0..256"):
            lower_program(parse_program("fn pipeline(input: Stream<UInt<8>>) -> Stream<UInt<8>> { input |> iterate(count=257, fn=fn x => x) }"), entry="pipeline")
