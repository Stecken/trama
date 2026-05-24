from __future__ import annotations

import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.emit import emit_report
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
        self.assertEqual(graph.channels[-1].capacity, 2)

        report = analyze_graph(graph)
        self.assertEqual(report.cycles, [])
        self.assertEqual(report.structural_deadlock_status, "passed")
        self.assertIn("boundedness: passed", emit_report(graph, report))

    def test_alu_lowers_zip_to_join3(self) -> None:
        source = (ROOT / "examples" / "alu.trama").read_text(encoding="utf-8")
        program = parse_program(source)
        graph = lower_program(program, entry="execute")

        kinds = [node.kind for node in graph.nodes]
        self.assertIn("Join3", kinds)
        self.assertIn("Map", kinds)
        self.assertEqual(len([node for node in graph.nodes if node.kind == "Input"]), 3)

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

