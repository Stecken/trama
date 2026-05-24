from __future__ import annotations

import unittest

from trama.analysis import analyze_graph
from trama.emit import emit_report, emit_sva
from trama.lower import lower_program
from trama.model import Channel, Graph, Node, PortRef
from trama.obligations import (
    list_obligations_for_graph,
    render_obligation_table,
    validate_obligation_coverage,
)
from trama.parser import parse_program
from trama.semantics import OPERATOR_SEMANTICS
from trama.simulator import SimulationError, simulate_tnet


def compile_source(source: str, entry: str) -> Graph:
    return lower_program(parse_program(source), entry=entry)


class PropertyAlignmentTests(unittest.TestCase):
    def test_every_current_operator_has_obligation_coverage(self) -> None:
        source = """
        fn coverage(
          left: Stream<UInt<8>>,
          right: Stream<UInt<8>>
        ) -> Stream<(UInt<8>, UInt<8>)> {
          let (a, b) = fork(left)
          let (r_merge, r_zip) = fork(right)
          drop(b)
          let m = merge(a, r_merge, policy = Fair)
          let f = m |> filter(fn x => x % 2 == 0)
          let y = f |> map(fn x => x + 1) |> buffer(depth = 1)
          zip(y, r_zip)
        }
        """
        graph = compile_source(source, "coverage")
        coverage = validate_obligation_coverage(graph)

        self.assertTrue(coverage)
        self.assertTrue(all(item.complete for item in coverage))

        covered_versions = {item.semantic_version for item in coverage}
        for required in [
            "map.v0.1",
            "filter.v0.1",
            "buffer.v0.1",
            "join.v0.1",
            "fork.v0.3",
            "drop.v0.3",
            "merge.v0.3",
        ]:
            self.assertIn(required, covered_versions)

    def test_obligation_registry_exposes_graph_obligations(self) -> None:
        graph = compile_source(
            """
            fn inc(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> map(fn x => x + 1)
            }
            """,
            "inc",
        )
        obligations = list_obligations_for_graph(graph)
        table = render_obligation_table(graph)

        self.assertIn("map_0", obligations)
        self.assertIn("MAP_PRODUCES_ONE", table)
        self.assertIn("severity=assert", table)

    def test_all_semantics_entries_have_rich_obligation_metadata(self) -> None:
        for semantic_version, semantics in OPERATOR_SEMANTICS.items():
            self.assertEqual(semantics.semantic_version, semantic_version)
            self.assertTrue(semantics.obligation_specs)
            for spec in semantics.obligation_specs:
                self.assertEqual(spec.semantic_version, semantic_version)
                self.assertTrue(spec.obligation_id)
                self.assertIn(spec.obligation_kind, {"safety", "liveness", "boundedness", "fairness", "assumption"})
                self.assertTrue(spec.natural_language_description)
                self.assertTrue(spec.sva_monitor_name)
                self.assertIn(spec.severity, {"assert", "assume", "cover", "report_only"})
                self.assertIn(spec.formal_status, {"checked", "report_only", "placeholder", "unsupported"})
                self.assertIn(spec.expected_harness, {"component", "node", "graph", "none"})
                if spec.formal_status != "checked":
                    self.assertTrue(spec.formal_reason)

    def test_report_includes_obligation_coverage(self) -> None:
        graph = compile_source(
            """
            fn inc(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> map(fn x => x + 1)
            }
            """,
            "inc",
        )
        text = emit_report(graph, analyze_graph(graph))

        self.assertIn("Obligation Coverage:", text)
        self.assertIn("map.v0.1:", text)
        self.assertIn("docs: yes", text)
        self.assertIn("properties.sv: yes", text)
        self.assertIn("simulator: yes", text)

    def test_properties_include_obligation_comments_and_node_ids(self) -> None:
        graph = compile_source(
            """
            fn inc(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> map(fn x => x + 1)
            }
            """,
            "inc",
        )
        sva = emit_sva(graph)

        self.assertIn("// TRAMA_OBLIGATION: MAP_PRODUCES_ONE", sva)
        self.assertIn("// operator: map.v0.1", sva)
        self.assertIn("// node: map_0", sva)
        self.assertIn("// kind: safety", sva)
        self.assertIn("// intent:", sva)

    def test_simulation_trace_includes_fired_nodes(self) -> None:
        graph = compile_source(
            """
            fn inc(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
              input |> map(fn x => x + 1)
            }
            """,
            "inc",
        )
        result = simulate_tnet(graph, {"input": [1]}, trace=True)

        self.assertTrue(result.trace)
        self.assertIn("fired_node", result.trace[0])
        self.assertIn("consumed_tokens", result.trace[0])
        self.assertIn("produced_tokens", result.trace[0])
        self.assertEqual(result.trace[0]["step"], 1)
        self.assertTrue(any(entry["fired_node"] == "map_0" for entry in result.trace))

    def test_simulation_trace_records_buffer_and_merge_details(self) -> None:
        graph = compile_source(
            """
            fn fair_buffered(
              left: Stream<UInt<8>>,
              right: Stream<UInt<8>>
            ) -> Stream<UInt<8>> {
              merge(left, right, policy = Fair) |> buffer(depth = 1)
            }
            """,
            "fair_buffered",
        )
        result = simulate_tnet(graph, {"left": [1], "right": [10]}, trace=True)

        merge_entries = [entry for entry in result.trace if entry["fired_node"] == "merge_0"]
        buffer_entries = [entry for entry in result.trace if entry["fired_node"] == "buffer_0"]
        self.assertTrue(merge_entries)
        self.assertTrue(buffer_entries)
        self.assertIn("merge_decision", merge_entries[0])
        self.assertIn("buffer_occupancy", buffer_entries[0])

    def test_simulator_invariant_violation_for_malformed_drop(self) -> None:
        graph = Graph(
            "bad_drop",
            "bad_drop",
            [],
            [
                Node("input", "Input", "input", [], ["out"], {"external_input": True}),
                Node("drop", "Drop", "drop", ["in"], ["out"], {"semantics": "drop.v0.3", "explicit_drop": True}),
                Node("output", "Output", "output", ["in"], [], {"external_output": True}),
            ],
            [
                Channel("c0", PortRef("input", "out"), PortRef("drop", "in"), "UInt<8>", "Bundled4Phase", 1),
                Channel("c1", PortRef("drop", "out"), PortRef("output", "in"), "UInt<8>", "Bundled4Phase", 1),
            ],
        )

        with self.assertRaisesRegex(SimulationError, "drop node drop cannot produce output"):
            simulate_tnet(graph, {"input": [1]}, trace=True)


if __name__ == "__main__":
    unittest.main()
