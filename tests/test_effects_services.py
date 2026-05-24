from __future__ import annotations

import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.effects import EffectsError, validate_effects_and_services
from trama.emit import emit_report, emit_sva
from trama.linearity import LinearityError
from trama.lower import lower_program
from trama.model import Channel, Graph, Node, PortRef
from trama.parser import parse_program
from trama.simulator import simulate_tnet


ROOT = Path(__file__).resolve().parents[1]


def compile_source(source: str, entry: str) -> Graph:
    return lower_program(parse_program(source), entry=entry)


class EffectsAndServicesTests(unittest.TestCase):
    def test_counter_example_compiles_to_service_call(self) -> None:
        source = (ROOT / "examples" / "counter.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="pipeline")
        service = next(node for node in graph.nodes if node.kind == "ServiceCall")

        self.assertEqual(graph.service_instances, {"counter0": "Counter"})
        self.assertEqual(service.metadata["service_id"], "counter0")
        self.assertEqual(service.metadata["method"], "inc")
        self.assertEqual(service.metadata["effect_type"], "Effect<UInt<32>>")
        self.assertEqual(service.metadata["ordering_domain"], "service:counter0")
        self.assertIn("service_call.v0.6", service.metadata["semantic_versions"])

    def test_counter_simulation_accumulates_state(self) -> None:
        graph = compile_source(
            """
            fn pipeline(input: Stream<UInt<32>>, counter0: Counter) -> Stream<UInt<32>> {
              input |> map_effect(fn x => counter0.inc(x))
            }
            """,
            "pipeline",
        )
        result = simulate_tnet(
            graph,
            {"input": [1, 2, 3], "services": {"counter0": {"initial": 0}}},
            trace=True,
        )

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [1, 3, 6])
        self.assertEqual(result.final_service_state, {"counter0": 6})
        self.assertEqual(len(result.service_call_trace), 3)
        self.assertEqual(result.service_call_trace[-1]["state_after"], 6)
        self.assertTrue(any("service_call" in entry for entry in result.trace))

    def test_report_and_properties_include_service_obligations(self) -> None:
        source = (ROOT / "examples" / "counter.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="pipeline")
        report = emit_report(graph, analyze_graph(graph))
        sva = emit_sva(graph)

        self.assertIn("Effects and Services:", report)
        self.assertIn("counter0: Counter", report)
        self.assertIn("service_call_0: Counter.inc", report)
        self.assertIn("COUNTER_RESPONSE_MATCHES_UPDATED_STATE", report)
        self.assertIn("// TRAMA_OBLIGATION: COUNTER_STATE_UPDATES_IN_ORDER", sva)
        self.assertIn("// service_id: counter0", sva)
        self.assertIn("// method: inc", sva)

    def test_service_call_inside_pure_map_is_rejected(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>, counter0: Counter) -> Stream<UInt<32>> {
          input |> map(fn x => counter0.inc(x))
        }
        """

        with self.assertRaisesRegex(Exception, "service call inside pure map"):
            lower_program(parse_program(source), entry="bad")

    def test_effect_type_cannot_be_treated_as_plain_value(self) -> None:
        source = """
        fn effectish(x: UInt<32>) -> Effect<UInt<32>> pure {
          x
        }

        fn bad(input: Stream<UInt<32>>) -> Stream<UInt<32>> {
          input |> map(effectish)
        }
        """

        with self.assertRaisesRegex(Exception, "Effect<T> cannot be treated"):
            lower_program(parse_program(source), entry="bad")

    def test_service_call_without_declared_service_is_rejected(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>) -> Stream<UInt<32>> {
          input |> map_effect(fn x => counter0.inc(x))
        }
        """

        with self.assertRaisesRegex(Exception, "undeclared service"):
            lower_program(parse_program(source), entry="bad")

    def test_malformed_service_node_without_service_id_is_rejected(self) -> None:
        graph = Graph(
            "bad_service",
            "bad_service",
            [],
            [
                Node(
                    "service_call_0",
                    "ServiceCall",
                    "service_call_0",
                    ["in"],
                    ["out"],
                    {
                        "service_type": "Counter",
                        "method": "inc",
                        "effect_type": "Effect<UInt<32>>",
                        "ordering_domain": "service:counter0",
                    },
                )
            ],
            [],
            service_instances={"counter0": "Counter"},
        )

        with self.assertRaisesRegex(EffectsError, "service_id"):
            validate_effects_and_services(graph)

    def test_effect_output_cannot_be_silently_discarded(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>, counter0: Counter) -> Stream<UInt<32>> {
          let (left, right) = fork(input)
          let effect_result = left |> map_effect(fn x => counter0.inc(x))
          right |> map(fn x => x)
        }
        """

        with self.assertRaisesRegex(LinearityError, "produced but never consumed"):
            lower_program(parse_program(source), entry="bad")

    def test_multiple_unordered_writers_to_same_service_are_rejected(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>, counter0: Counter) -> Stream<UInt<32>> {
          let (left, right) = fork(input)
          let a = left |> map_effect(fn x => counter0.inc(x))
          let b = right |> map_effect(fn x => counter0.inc(x))
          merge(a, b, policy = PriorityLeft)
        }
        """

        with self.assertRaisesRegex(EffectsError, "multiple unordered writers"):
            lower_program(parse_program(source), entry="bad")

    def test_service_calls_are_tagged_with_ordering_domain(self) -> None:
        graph = compile_source(
            """
            fn pipeline(input: Stream<UInt<32>>, counter0: Counter) -> Stream<UInt<32>> {
              input |> map_effect(fn x => counter0.inc(x))
            }
            """,
            "pipeline",
        )
        service = next(node for node in graph.nodes if node.kind == "ServiceCall")

        self.assertEqual(service.metadata["ordering_domain"], "service:counter0")


if __name__ == "__main__":
    unittest.main()
