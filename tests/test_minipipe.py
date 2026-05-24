from __future__ import annotations

import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.effects import EffectsError, validate_effects_and_services
from trama.emit import emit_report, emit_sva
from trama.lower import lower_program
from trama.model import Channel, Graph, Node, PortRef
from trama.parser import parse_program
from trama.reference import execute_minipipe_reference
from trama.simulator import SimulationError, simulate_tnet


ROOT = Path(__file__).resolve().parents[1]


def compile_source(source: str, entry: str) -> Graph:
    return lower_program(parse_program(source), entry=entry)


class MinipipeTests(unittest.TestCase):
    def test_minipipe_example_compiles(self) -> None:
        source = (ROOT / "examples" / "minipipe.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="minipipe")

        self.assertEqual(
            [node.kind for node in graph.nodes],
            [
                "Input",
                "Decode",
                "ReadOperands",
                "ExecuteAlu",
                "SpeculativeTag",
                "Commit",
                "ServiceCall",
                "Output",
            ],
        )
        self.assertEqual(graph.service_instances, {"regs0": "RegFile"})
        self.assertEqual(graph.channels[3].payload_type, "ExecResult")
        self.assertEqual(graph.channels[5].payload_type, "Committed<ExecResult>")

    def test_minipipe_simulation_matches_reference(self) -> None:
        source = (ROOT / "examples" / "minipipe.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="minipipe")
        fixture = {
            "instrs": [
                {"op": "MovImm", "rd": 1, "imm": 10},
                {"op": "MovImm", "rd": 2, "imm": 20},
                {"op": "Add", "rd": 3, "rs1": 1, "rs2": 2},
                {"op": "AddImm", "rd": 4, "rs1": 3, "imm": 5},
            ],
            "services": {"regs0": {"registers": {"1": 0, "2": 0, "3": 0, "4": 0}}},
        }
        result = simulate_tnet(graph, fixture, trace=True)
        reference = execute_minipipe_reference(
            fixture["instrs"],
            fixture["services"]["regs0"]["registers"],
        )

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], ["Ack", "Ack", "Ack", "Ack"])
        self.assertEqual(
            result.final_register_state["regs0"],
            {"1": 10, "2": 20, "3": 30, "4": 35},
        )
        self.assertEqual(result.final_register_state["regs0"], reference)
        self.assertTrue(result.reference_match)
        self.assertEqual(len(result.instruction_trace), 4)
        self.assertEqual(len(result.operand_read_trace), 4)
        self.assertEqual(len(result.execution_trace), 4)

    def test_minipipe_report_and_properties_include_pipeline_obligations(self) -> None:
        source = (ROOT / "examples" / "minipipe.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="minipipe")
        sim = simulate_tnet(
            graph,
            {
                "instrs": [{"op": "MovImm", "rd": 1, "imm": 7}],
                "services": {"regs0": {"registers": {"1": 0}}},
            },
        )
        report = analyze_graph(graph)
        report.simulation = sim
        text = emit_report(graph, report)
        sva = emit_sva(graph)

        self.assertIn("Minimal Execution Pipeline:", text)
        self.assertIn("sequential reference comparison: passed", text)
        self.assertIn("DECODE_PRODUCES_ONE_DECODED_INSTR", sva)
        self.assertIn("READ_OPERANDS_RETURNS_CURRENT_COMMITTED_REGS", sva)
        self.assertIn("EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT", sva)
        self.assertIn("MINIPIPE_FINAL_STATE_MATCHES_SEQUENTIAL_SEMANTICS", sva)

    def test_unknown_instruction_op_is_rejected(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "minipipe.trama").read_text(encoding="utf-8")),
            entry="minipipe",
        )

        with self.assertRaisesRegex(SimulationError, "unknown instruction op"):
            simulate_tnet(
                graph,
                {
                    "instrs": [{"op": "Mul", "rd": 1, "rs1": 1, "rs2": 2}],
                    "services": {"regs0": {"registers": {}}},
                },
            )

    def test_invalid_register_id_is_rejected(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "minipipe.trama").read_text(encoding="utf-8")),
            entry="minipipe",
        )

        with self.assertRaisesRegex(SimulationError, "out of range"):
            simulate_tnet(
                graph,
                {
                    "instrs": [{"op": "MovImm", "rd": 32, "imm": 1}],
                    "services": {"regs0": {"registers": {}}},
                },
            )

    def test_read_operands_without_regfile_service_id_is_rejected(self) -> None:
        graph = Graph(
            "bad_read",
            "bad_read",
            [],
            [Node("read", "ReadOperands", "read", ["in"], ["out"], {"semantics": "read_operands.v0.8"})],
            [],
        )

        with self.assertRaisesRegex(EffectsError, "service_id"):
            validate_effects_and_services(graph)

    def test_execute_alu_with_malformed_operands_is_rejected(self) -> None:
        graph = Graph(
            "bad_execute",
            "bad_execute",
            [],
            [
                Node("input", "Input", "input", [], ["out"], {"external_input": True}),
                Node("execute_alu_0", "ExecuteAlu", "execute_alu_0", ["in"], ["out"], {"semantics": "execute_alu.v0.8"}),
                Node("output", "Output", "output", ["in"], [], {"external_output": True}),
            ],
            [
                Channel("c0", PortRef("input", "out"), PortRef("execute_alu_0", "in"), "Operands", "Bundled4Phase", 1),
                Channel("c1", PortRef("execute_alu_0", "out"), PortRef("output", "in"), "ExecResult", "Bundled4Phase", 1),
            ],
        )

        with self.assertRaisesRegex(SimulationError, "unknown instruction op"):
            simulate_tnet(graph, {"input": [{"op": "Bogus", "rd": 1}]})

    def test_writeback_without_commit_remains_rejected(self) -> None:
        source = """
        type Instr = {}
        type DecodedInstr = {}
        type Operands = {}
        type ExecResult = {}

        fn bad(instrs: Stream<Instr>) -> Stream<Ack> {
          instrs
            |> decode
            |> read_operands(regs0)
            |> execute_alu
            |> map(fn r => speculative(r))
            |> map_effect(fn committed => regs0.write(committed.rd, committed.value))
        }
        """

        with self.assertRaisesRegex(Exception, "Speculative<T> cannot write architectural state"):
            lower_program(parse_program(source), entry="bad")


if __name__ == "__main__":
    unittest.main()
