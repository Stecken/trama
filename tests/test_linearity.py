from __future__ import annotations

import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.emit import emit_report
from trama.linearity import LinearityError, validate_linear_stream_usage
from trama.lower import lower_program
from trama.model import Channel, Graph, Node, PortRef
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


def node(
    node_id: str,
    kind: str = "Map",
    inputs: list[str] | None = None,
    outputs: list[str] | None = None,
    **metadata: object,
) -> Node:
    return Node(
        id=node_id,
        kind=kind,
        label=node_id,
        inputs=inputs or [],
        outputs=outputs or [],
        metadata=metadata,
    )


def channel(
    channel_id: str,
    source_node: str,
    source_port: str,
    target_node: str,
    target_port: str,
) -> Channel:
    return Channel(
        id=channel_id,
        source=PortRef(source_node, source_port),
        target=PortRef(target_node, target_port),
        payload_type="UInt<8>",
        protocol="Bundled4Phase",
        capacity=1,
    )


def graph(nodes: list[Node], channels: list[Channel]) -> Graph:
    return Graph(
        name="linearity_case",
        function="linearity_case",
        type_defs=[],
        nodes=nodes,
        channels=channels,
    )


class LinearityTests(unittest.TestCase):
    def test_event_pipeline_linearity_is_accepted(self) -> None:
        source = (ROOT / "examples" / "event_pipeline.trama").read_text(encoding="utf-8")
        tnet = lower_program(parse_program(source), entry="pipeline")
        report = validate_linear_stream_usage(tnet)

        self.assertEqual(report.status, "accepted")
        self.assertEqual(report.implicit_fanout_count, 0)
        self.assertEqual(report.implicit_discard_count, 0)
        self.assertEqual(report.implicit_merge_count, 0)

    def test_alu_join_linearity_is_accepted(self) -> None:
        source = (ROOT / "examples" / "alu.trama").read_text(encoding="utf-8")
        tnet = lower_program(parse_program(source), entry="execute")
        report = validate_linear_stream_usage(tnet)

        self.assertEqual(report.status, "accepted")
        self.assertEqual(report.external_input_count, 3)
        self.assertEqual(report.external_output_count, 1)

    def test_buffer_pipeline_still_compiles(self) -> None:
        source = """
        fn buffered(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
          input |> buffer(depth = 1)
        }
        """
        tnet = lower_program(parse_program(source), entry="buffered")
        report = validate_linear_stream_usage(tnet)

        self.assertEqual(report.status, "accepted")
        self.assertEqual([item.kind for item in tnet.nodes], ["Input", "Buffer", "Output"])

    def test_one_stream_consumed_by_two_map_nodes_without_fork_is_rejected(self) -> None:
        tnet = graph(
            [
                node("input", "Input", outputs=["out"], external_input=True),
                node("map_a", inputs=["in"], outputs=["out"]),
                node("map_b", inputs=["in"], outputs=["out"]),
                node("out_a", "Output", inputs=["in"], external_output=True),
                node("out_b", "Output", inputs=["in"], external_output=True),
            ],
            [
                channel("shared", "input", "out", "map_a", "in"),
                channel("shared", "input", "out", "map_b", "in"),
                channel("a_out", "map_a", "out", "out_a", "in"),
                channel("b_out", "map_b", "out", "out_b", "in"),
            ],
        )

        with self.assertRaisesRegex(LinearityError, "more than one consumer"):
            validate_linear_stream_usage(tnet)

    def test_internal_stream_produced_but_never_consumed_is_rejected(self) -> None:
        tnet = graph(
            [
                node("input", "Input", outputs=["out"], external_input=True),
                node("map", inputs=["in"], outputs=["out"]),
            ],
            [channel("c0", "input", "out", "map", "in")],
        )

        with self.assertRaisesRegex(LinearityError, "produced but never consumed"):
            validate_linear_stream_usage(tnet)

    def test_internal_stream_consumed_but_never_produced_is_rejected(self) -> None:
        tnet = graph(
            [
                node("map", inputs=["in"], outputs=["out"]),
                node("output", "Output", inputs=["in"], external_output=True),
            ],
            [channel("c0", "map", "out", "output", "in")],
        )

        with self.assertRaisesRegex(LinearityError, "consumed but never produced"):
            validate_linear_stream_usage(tnet)

    def test_two_nodes_producing_same_stream_without_merge_is_rejected(self) -> None:
        tnet = graph(
            [
                node("a", outputs=["out"]),
                node("b", outputs=["out"]),
                node("out_a", "Output", inputs=["in"], external_output=True),
                node("out_b", "Output", inputs=["in"], external_output=True),
            ],
            [
                channel("same_stream", "a", "out", "out_a", "in"),
                channel("same_stream", "b", "out", "out_b", "in"),
            ],
        )

        with self.assertRaisesRegex(LinearityError, "more than one producer"):
            validate_linear_stream_usage(tnet)

    def test_many_to_one_implicit_merge_is_rejected(self) -> None:
        tnet = graph(
            [
                node("a", outputs=["out"]),
                node("b", outputs=["out"]),
                node("map", inputs=["in"], outputs=["out"]),
                node("output", "Output", inputs=["in"], external_output=True),
            ],
            [
                channel("a_to_map", "a", "out", "map", "in"),
                channel("b_to_map", "b", "out", "map", "in"),
                channel("map_to_output", "map", "out", "output", "in"),
            ],
        )

        with self.assertRaisesRegex(LinearityError, "without explicit merge"):
            validate_linear_stream_usage(tnet)

    def test_hidden_fanout_created_by_lowering_is_rejected(self) -> None:
        tnet = graph(
            [
                node("producer", outputs=["out"]),
                node("left", inputs=["in"], outputs=["out"]),
                node("right", inputs=["in"], outputs=["out"]),
                node("left_output", "Output", inputs=["in"], external_output=True),
                node("right_output", "Output", inputs=["in"], external_output=True),
            ],
            [
                channel("left_in", "producer", "out", "left", "in"),
                channel("right_in", "producer", "out", "right", "in"),
                channel("left_out", "left", "out", "left_output", "in"),
                channel("right_out", "right", "out", "right_output", "in"),
            ],
        )

        with self.assertRaisesRegex(LinearityError, "hidden fanout"):
            validate_linear_stream_usage(tnet)

    def test_graph_boundaries_are_accepted_as_open_resource_edges(self) -> None:
        source = """
        fn identity(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
          input |> map(fn x => x)
        }
        """
        tnet = lower_program(parse_program(source), entry="identity")
        report = validate_linear_stream_usage(tnet)

        self.assertEqual(report.external_input_count, 1)
        self.assertEqual(report.external_output_count, 1)

        compiler_report = emit_report(tnet, analyze_graph(tnet))
        self.assertIn("Linear Token Discipline:", compiler_report)
        self.assertIn("status: accepted", compiler_report)
        self.assertIn("c0: <external input> -> map_0", compiler_report)
        self.assertIn("c1: map_0 -> <external output>", compiler_report)


if __name__ == "__main__":
    unittest.main()

