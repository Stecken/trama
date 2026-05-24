from __future__ import annotations

import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.emit import emit_report, emit_sva
from trama.lower import lower_program
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


class CompilerTests(unittest.TestCase):
    def test_event_pipeline_lowers_to_filter_map_buffer(self) -> None:
        source = (ROOT / "examples" / "event_pipeline.trama").read_text(encoding="utf-8")
        program = parse_program(source)
        graph = lower_program(program, entry="pipeline")

        self.assertEqual(graph.name, "pipeline")
        self.assertEqual([node.kind for node in graph.nodes], ["Input", "Filter", "Map", "Buffer", "Output"])

        filter_node = graph.nodes[1]
        map_node = graph.nodes[2]
        buffer_node = graph.nodes[3]
        self.assertEqual(filter_node.metadata["semantics"], "filter.v0.1")
        self.assertEqual(filter_node.metadata["discard"], "explicit")
        self.assertEqual(map_node.metadata["semantics"], "map.v0.1")
        self.assertEqual(map_node.metadata["function"], "transform")
        self.assertEqual(buffer_node.metadata["semantics"], "buffer.v0.1")
        self.assertEqual(buffer_node.metadata["depth"], 2)
        self.assertTrue(all(channel.capacity > 0 for channel in graph.channels))
        self.assertEqual(graph.channels[-1].capacity, 1)

        report = analyze_graph(graph)
        self.assertEqual(report.cycles, [])
        self.assertEqual(report.structural_deadlock_status, "passed")
        text_report = emit_report(graph, report)
        self.assertIn("boundedness: passed", text_report)
        self.assertIn("filter_0: filter.v0.1", text_report)
        self.assertIn("map_0: map.v0.1", text_report)
        self.assertIn("buffer_0: buffer.v0.1", text_report)
        self.assertIn("BUFFER_OCCUPANCY_BOUNDED", text_report)

    def test_alu_lowers_zip_to_join3(self) -> None:
        source = (ROOT / "examples" / "alu.trama").read_text(encoding="utf-8")
        program = parse_program(source)
        graph = lower_program(program, entry="execute")

        kinds = [node.kind for node in graph.nodes]
        self.assertIn("Join3", kinds)
        self.assertIn("Map", kinds)
        self.assertEqual(len([node for node in graph.nodes if node.kind == "Input"]), 3)

        join = next(node for node in graph.nodes if node.kind == "Join3")
        self.assertEqual(join.inputs, ["in0", "in1", "in2"])
        self.assertEqual(join.outputs, ["out"])
        self.assertEqual(join.metadata["semantics"], "join.v0.1")
        self.assertEqual(join.metadata["arity"], 3)

        join_out = next(channel for channel in graph.channels if channel.source.node == join.id)
        self.assertEqual(join_out.payload_type, "(UInt<32>, UInt<32>, Op)")

    def test_generated_sva_names_operator_obligations(self) -> None:
        event_source = (ROOT / "examples" / "event_pipeline.trama").read_text(encoding="utf-8")
        event_graph = lower_program(parse_program(event_source), entry="pipeline")
        event_sva = emit_sva(event_graph)

        self.assertIn("filter_0_FILTER_PRODUCES_ZERO_OR_ONE", event_sva)
        self.assertIn("map_0_MAP_PRODUCES_ONE", event_sva)
        self.assertIn("buffer_0_BUFFER_OCCUPANCY_BOUNDED", event_sva)
        self.assertIn("buffer_0_DEPTH = 2", event_sva)

        alu_source = (ROOT / "examples" / "alu.trama").read_text(encoding="utf-8")
        alu_graph = lower_program(parse_program(alu_source), entry="execute")
        alu_sva = emit_sva(alu_graph)
        self.assertIn("join3_0_JOIN_CONSUMES_ALL_INPUTS", alu_sva)
        self.assertIn("join3_0_JOIN_NO_EARLY_OUTPUT", alu_sva)

    def test_buffer_depth_zero_is_rejected(self) -> None:
        source = """
        fn bad(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
          input |> buffer(depth = 0)
        }
        """
        program = parse_program(source)
        with self.assertRaisesRegex(Exception, "positive"):
            lower_program(program, entry="bad")

    def test_operator_semantics_document_covers_supported_operators(self) -> None:
        document = (ROOT / "docs" / "OPERATOR_SEMANTICS.md").read_text(encoding="utf-8")
        for heading in ["## `map`", "## `filter`", "## `buffer`", "## `zip` / `join`"]:
            self.assertIn(heading, document)
        for section in [
            "1. Inputs and Outputs",
            "2. Token Consumption Rule",
            "3. Token Production Rule",
            "4. Ordering Guarantees",
            "5. Backpressure Behavior",
            "6. Capacity and Boundedness Rules",
            "7. Safety Properties",
            "8. Liveness Assumptions",
            "9. Generated SVA/Property Obligations",
            "10. Tests",
        ]:
            self.assertIn(section, document)

    def test_speculative_write_is_rejected(self) -> None:
        source = """
        type Result = {
          rd: RegId,
          value: UInt<32>
        }

        fn bad_writeback(
          results: Stream<Speculative<Result>>,
          regs: RegFile
        ) -> Stream<Ack> {
          results |> map_effect(fn r => regs.write(r.rd, r.value))
        }
        """
        program = parse_program(source)
        with self.assertRaisesRegex(Exception, "Speculative"):
            lower_program(program, entry="bad_writeback")


if __name__ == "__main__":
    unittest.main()
