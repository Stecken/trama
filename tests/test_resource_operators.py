from __future__ import annotations

import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.emit import emit_report, emit_sva
from trama.linearity import LinearityError, validate_linear_stream_usage
from trama.lower import lower_program
from trama.model import Channel, Graph, Node, PortRef
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


def node(
    node_id: str,
    kind: str,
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
    payload_type: str = "UInt<8>",
) -> Channel:
    return Channel(
        id=channel_id,
        source=PortRef(source_node, source_port),
        target=PortRef(target_node, target_port),
        payload_type=payload_type,
        protocol="Bundled4Phase",
        capacity=1,
    )


def graph(nodes: list[Node], channels: list[Channel]) -> Graph:
    return Graph("resource_case", "resource_case", [], nodes, channels)


class ResourceOperatorTests(unittest.TestCase):
    def test_fork_allows_one_input_to_feed_two_downstream_maps(self) -> None:
        source = (ROOT / "examples" / "fork.trama").read_text(encoding="utf-8")
        tnet = lower_program(parse_program(source), entry="fork_example")
        kinds = [item.kind for item in tnet.nodes]

        self.assertIn("Fork", kinds)
        self.assertEqual(kinds.count("Map"), 2)
        validate_linear_stream_usage(tnet)

        report = emit_report(tnet, analyze_graph(tnet))
        self.assertIn("Explicit Resource Operators:", report)
        self.assertIn("fork.v0.3", report)
        self.assertIn("FORK_DUPLICATES_EXACTLY_ONCE", report)

        sva = emit_sva(tnet)
        self.assertIn("fork_0_FORK_WAITS_FOR_ALL_OUTPUTS", sva)

    def test_drop_allows_explicit_internal_discard(self) -> None:
        source = (ROOT / "examples" / "drop.trama").read_text(encoding="utf-8")
        tnet = lower_program(parse_program(source), entry="drop_example")
        kinds = [item.kind for item in tnet.nodes]

        self.assertIn("Fork", kinds)
        self.assertIn("Drop", kinds)
        validate_linear_stream_usage(tnet)

        report = emit_report(tnet, analyze_graph(tnet))
        self.assertIn("drop.v0.3", report)
        self.assertIn("DROP_CONSUMES_EXPLICITLY", report)

        sva = emit_sva(tnet)
        self.assertIn("drop_0_DROP_NO_OUTPUT", sva)

    def test_merge_requires_policy_and_combines_two_streams(self) -> None:
        source = (ROOT / "examples" / "merge.trama").read_text(encoding="utf-8")
        tnet = lower_program(parse_program(source), entry="merge_example")
        merge = next(item for item in tnet.nodes if item.kind == "Merge")

        self.assertEqual(merge.metadata["policy"], "PriorityLeft")
        validate_linear_stream_usage(tnet)

        report = emit_report(tnet, analyze_graph(tnet))
        self.assertIn("Merge policy=PriorityLeft", report)
        self.assertIn("MERGE_POLICY_DECLARED", report)

        sva = emit_sva(tnet)
        self.assertIn("merge_0_MERGE_OUTPUT_FROM_VALID_INPUT", sva)

    def test_fair_merge_emits_fairness_assumption(self) -> None:
        source = """
        fn fair_merge(
          left: Stream<UInt<8>>,
          right: Stream<UInt<8>>
        ) -> Stream<UInt<8>> {
          merge(left, right, policy = Fair)
        }
        """
        tnet = lower_program(parse_program(source), entry="fair_merge")
        report = emit_report(tnet, analyze_graph(tnet))
        sva = emit_sva(tnet)

        self.assertIn("MERGE_FAIRNESS_ASSUMPTION", report)
        self.assertIn("assume property (merge_0_MERGE_FAIRNESS_ASSUMPTION)", sva)

    def test_fork_output_left_unused_is_rejected(self) -> None:
        source = """
        fn bad_fork(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
          let (left, right) = fork(input)
          left |> map(fn x => x)
        }
        """
        with self.assertRaisesRegex(LinearityError, "produced but never consumed"):
            lower_program(parse_program(source), entry="bad_fork")

    def test_merge_without_policy_is_rejected(self) -> None:
        source = """
        fn bad_merge(
          left: Stream<UInt<8>>,
          right: Stream<UInt<8>>
        ) -> Stream<UInt<8>> {
          merge(left, right)
        }
        """
        with self.assertRaisesRegex(Exception, "explicit policy"):
            lower_program(parse_program(source), entry="bad_merge")

    def test_implicit_fanout_remains_rejected(self) -> None:
        tnet = graph(
            [
                node("producer", "Map", outputs=["out"]),
                node("left", "Map", inputs=["in"], outputs=["out"]),
                node("right", "Map", inputs=["in"], outputs=["out"]),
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

    def test_implicit_discard_remains_rejected(self) -> None:
        tnet = graph(
            [node("producer", "Map", outputs=["out"])],
            [],
        )

        with self.assertRaisesRegex(LinearityError, "produced but never consumed"):
            validate_linear_stream_usage(tnet)

    def test_implicit_merge_remains_rejected(self) -> None:
        tnet = graph(
            [
                node("a", "Map", outputs=["out"]),
                node("b", "Map", outputs=["out"]),
                node("consumer", "Map", inputs=["in"], outputs=["out"]),
                node("output", "Output", inputs=["in"], external_output=True),
            ],
            [
                channel("a_to_consumer", "a", "out", "consumer", "in"),
                channel("b_to_consumer", "b", "out", "consumer", "in"),
                channel("consumer_to_output", "consumer", "out", "output", "in"),
            ],
        )

        with self.assertRaisesRegex(LinearityError, "without explicit merge"):
            validate_linear_stream_usage(tnet)

    def test_drop_cannot_produce_output(self) -> None:
        tnet = graph(
            [
                node("input", "Input", outputs=["out"], external_input=True),
                node("drop", "Drop", inputs=["in"], outputs=["out"], semantics="drop.v0.3", explicit_drop=True),
                node("output", "Output", inputs=["in"], external_output=True),
            ],
            [
                channel("c0", "input", "out", "drop", "in"),
                channel("c1", "drop", "out", "output", "in"),
            ],
        )

        with self.assertRaisesRegex(LinearityError, "drop cannot produce output"):
            validate_linear_stream_usage(tnet)

    def test_merge_of_incompatible_stream_types_is_rejected(self) -> None:
        source = """
        fn bad_types(
          left: Stream<UInt<8>>,
          right: Stream<UInt<16>>
        ) -> Stream<UInt<8>> {
          merge(left, right, policy = PriorityLeft)
        }
        """

        with self.assertRaisesRegex(Exception, "types must match"):
            lower_program(parse_program(source), entry="bad_types")


if __name__ == "__main__":
    unittest.main()

