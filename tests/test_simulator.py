from __future__ import annotations

import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.emit import emit_report
from trama.lower import lower_program
from trama.model import Channel, Graph, Node, PortRef
from trama.parser import parse_program
from trama.simulator import simulate_tnet


ROOT = Path(__file__).resolve().parents[1]


def compile_source(source: str, entry: str) -> Graph:
    return lower_program(parse_program(source), entry=entry)


def example_graph(name: str, entry: str) -> Graph:
    source = (ROOT / "examples" / name).read_text(encoding="utf-8")
    return compile_source(source, entry)


def node(
    node_id: str,
    kind: str,
    inputs: list[str] | None = None,
    outputs: list[str] | None = None,
    **metadata: object,
) -> Node:
    return Node(node_id, kind, node_id, inputs or [], outputs or [], metadata)


def channel(
    channel_id: str,
    source_node: str,
    source_port: str,
    target_node: str,
    target_port: str,
    capacity: int = 1,
) -> Channel:
    return Channel(
        channel_id,
        PortRef(source_node, source_port),
        PortRef(target_node, target_port),
        "UInt<8>",
        "Bundled4Phase",
        capacity,
    )


class SimulatorTests(unittest.TestCase):
    def test_map_produces_one_output_per_input(self) -> None:
        graph = compile_source(
            """
            fn inc(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> map(fn x => x + 1)
            }
            """,
            "inc",
        )
        result = simulate_tnet(graph, {"input": [1, 2, 3]})

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [2, 3, 4])
        self.assertEqual(result.consumed_input_counts["input"], 3)
        self.assertEqual(result.produced_output_counts["output"], 3)

    def test_filter_produces_zero_or_one_output_per_input(self) -> None:
        graph = compile_source(
            """
            fn even(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> filter(fn x => x % 2 == 0)
            }
            """,
            "even",
        )
        result = simulate_tnet(graph, {"input": [1, 2, 3, 4]})

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [2, 4])
        self.assertEqual(result.consumed_input_counts["input"], 4)

    def test_buffer_preserves_order_and_bounded_depth(self) -> None:
        graph = compile_source(
            """
            fn buffered(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> buffer(depth = 1)
            }
            """,
            "buffered",
        )
        result = simulate_tnet(graph, {"input": [3, 1, 4]})

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [3, 1, 4])
        self.assertEqual(result.remaining_channel_queues, {"c0": [], "c1": []})

    def test_join_waits_for_all_inputs(self) -> None:
        graph = example_graph("alu.trama", "execute")
        result = simulate_tnet(graph, {"a": [1], "b": [], "op": ["Add"]})

        self.assertFalse(result.quiesced)
        self.assertTrue(result.stuck)
        self.assertEqual(result.outputs["output"], [])
        self.assertEqual(result.node_firing_counts["join3_0"], 0)

    def test_fork_duplicates_exactly_once_to_each_output(self) -> None:
        graph = example_graph("fork.trama", "fork_example")
        result = simulate_tnet(graph, {"input": [1, 2]})

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [[2, 3], [3, 4]])
        self.assertEqual(result.node_firing_counts["fork_0"], 2)

    def test_drop_consumes_and_produces_no_output(self) -> None:
        graph = example_graph("drop.trama", "drop_example")
        result = simulate_tnet(graph, {"input": [1, 2, 3]})

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [1, 2, 3])
        self.assertEqual(result.node_firing_counts["drop_0"], 3)

    def test_merge_priority_policy_is_deterministic(self) -> None:
        graph = example_graph("merge.trama", "merge_example")
        result = simulate_tnet(graph, {"left": [1, 2], "right": [10, 20]})

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [1, 2, 10, 20])

    def test_merge_fair_policy_alternates_deterministically(self) -> None:
        graph = compile_source(
            """
            fn fair_merge(
              left: Stream<UInt<8>>,
              right: Stream<UInt<8>>
            ) -> Stream<UInt<8>> {
              merge(left, right, policy = Fair)
            }
            """,
            "fair_merge",
        )
        result = simulate_tnet(graph, {"left": [1, 2, 3], "right": [10, 20, 30]})

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [1, 10, 2, 20, 3, 30])

    def test_simulation_detects_stuck_graph_when_tokens_cannot_progress(self) -> None:
        graph = Graph(
            "stuck_case",
            "stuck_case",
            [],
            [
                node("input", "Input", outputs=["out"], external_input=True),
                node("map", "Map", inputs=["in"], outputs=["out"], function="fn x => x"),
                node("output", "Output", inputs=["in"], external_output=True),
            ],
            [
                channel("c0", "input", "out", "map", "in", capacity=1),
                channel("c1", "map", "out", "output", "in", capacity=0),
            ],
        )
        result = simulate_tnet(graph, {"input": [1]}, max_steps=10)

        self.assertFalse(result.quiesced)
        self.assertTrue(result.stuck)
        self.assertEqual(result.remaining_channel_queues["c0"], [1])

    def test_max_steps_prevents_unbounded_execution(self) -> None:
        graph = compile_source(
            """
            fn inc(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> map(fn x => x + 1)
            }
            """,
            "inc",
        )
        result = simulate_tnet(graph, {"input": [1, 2, 3]}, max_steps=1)

        self.assertFalse(result.quiesced)
        self.assertTrue(result.max_steps_reached)
        self.assertFalse(result.stuck)

    def test_report_summarizes_simulation_when_present(self) -> None:
        graph = compile_source(
            """
            fn inc(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> map(fn x => x + 1)
            }
            """,
            "inc",
        )
        result = simulate_tnet(graph, {"input": [1]})
        report = analyze_graph(graph)
        report.simulation = result

        text = emit_report(graph, report)
        self.assertIn("Abstract Simulation:", text)
        self.assertIn("run: yes", text)
        self.assertIn("output: 1", text)


if __name__ == "__main__":
    unittest.main()
