from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.activity import evaluate_activity
from trama.analysis import analyze_graph
from trama.cli import main
from trama.emit import emit_report, emit_sva
from trama.energy_model import estimate_energy
from trama.lower import lower_program
from trama.parser import parse_program
from trama.simulator import SimulationError, simulate_tnet
from trama.testcpu_reference import (
    TestCPUReferenceError,
    execute_testcpu_fixture,
    execute_testcpu_reference,
)


ROOT = Path(__file__).resolve().parents[1]


def _testcpu_graph():
    return lower_program(
        parse_program((ROOT / "examples" / "testcpu.trama").read_text(encoding="utf-8")),
        entry="testcpu",
    )


def _testcpu_fixture() -> dict:
    return json.loads((ROOT / "examples" / "testcpu.inputs.json").read_text(encoding="utf-8"))


class TestCPUTests(unittest.TestCase):
    def test_testcpu_example_compiles(self) -> None:
        graph = _testcpu_graph()

        self.assertEqual(graph.name, "testcpu")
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
        execute = next(node for node in graph.nodes if node.kind == "ExecuteAlu")
        self.assertIn("testcpu.execute_alu.v1.9", execute.metadata["semantic_versions"])
        self.assertEqual(graph.service_instances, {"regs0": "RegFile"})

    def test_testcpu_simulation_final_regs_match_reference(self) -> None:
        graph = _testcpu_graph()
        fixture = _testcpu_fixture()
        result = simulate_tnet(graph, fixture, trace=True)
        reference = execute_testcpu_fixture(fixture)

        self.assertTrue(result.quiesced)
        self.assertTrue(result.reference_match)
        self.assertEqual(result.outputs["output"], ["Ack"] * 8)
        self.assertEqual(
            result.final_register_state["regs0"],
            {"0": 0, "1": 10, "2": 20, "3": 30, "4": 20, "5": 20, "6": 30, "7": 25},
        )
        self.assertEqual(result.final_register_state["regs0"], reference)
        self.assertEqual(result.reference_final_register_state["regs0"], reference)
        self.assertEqual(len(result.instruction_trace), 8)
        self.assertEqual(len(result.decoded_trace), 8)
        self.assertEqual(len(result.operand_read_trace), 8)
        self.assertEqual(len(result.execution_trace), 8)
        self.assertEqual(len(result.commit_trace), 8)
        self.assertEqual(len(result.writeback_trace), 8)

    def test_supported_testcpu_ops_execute_correctly(self) -> None:
        program = [
            {"op": "Nop"},
            {"op": "MovImm", "rd": 1, "imm": 7},
            {"op": "AddImm", "rd": 2, "rs1": 1, "imm": 5},
            {"op": "Add", "rd": 3, "rs1": 1, "rs2": 2},
            {"op": "Sub", "rd": 4, "rs1": 3, "rs2": 1},
            {"op": "And", "rd": 5, "rs1": 3, "rs2": 4},
            {"op": "Or", "rd": 6, "rs1": 5, "rs2": 1},
            {"op": "Xor", "rd": 7, "rs1": 6, "rs2": 1},
        ]

        self.assertEqual(
            execute_testcpu_reference(program, {"0": 99}),
            {"0": 0, "1": 7, "2": 12, "3": 19, "4": 12, "5": 0, "6": 7, "7": 0},
        )

    def test_report_and_properties_include_testcpu_obligations(self) -> None:
        graph = _testcpu_graph()
        sim = simulate_tnet(graph, _testcpu_fixture(), trace=True)
        report = analyze_graph(graph)
        report.simulation = sim
        text = emit_report(graph, report)
        sva = emit_sva(graph)

        self.assertIn("TestCPU Demonstrator:", text)
        self.assertIn("instruction count: 8", text)
        self.assertIn("reference match: True", text)
        self.assertIn("TESTCPU_DECODE_ONE", sva)
        self.assertIn("TESTCPU_READ_OPERANDS_CURRENT_COMMITTED_STATE", sva)
        self.assertIn("TESTCPU_EXECUTE_ALU_MATCHES_ISA", sva)
        self.assertIn("TESTCPU_RESULT_SPECULATIVE_BEFORE_COMMIT", sva)
        self.assertIn("TESTCPU_WRITEBACK_REQUIRES_COMMITTED", sva)
        self.assertIn("TESTCPU_FINAL_STATE_MATCHES_REFERENCE", sva)

    def test_activity_and_energy_work_for_testcpu(self) -> None:
        graph = _testcpu_graph()
        sim = simulate_tnet(graph, _testcpu_fixture(), trace=True)
        activity = evaluate_activity(graph, sim, "examples/testcpu.trama", "testcpu")
        energy = estimate_energy(graph, activity, "examples/testcpu.trama", "testcpu")

        self.assertEqual(activity["total_input_tokens"], 8)
        self.assertGreater(energy["estimated_total_energy_units"], 0)
        self.assertIsNotNone(energy["energy_per_instruction"])
        self.assertGreater(energy["regfile_read_energy_units"], 0)
        self.assertGreater(energy["regfile_write_energy_units"], 0)
        self.assertGreater(energy["commit_energy_units"], 0)

    def test_unknown_opcode_is_rejected(self) -> None:
        graph = _testcpu_graph()

        with self.assertRaisesRegex(SimulationError, "unknown instruction op"):
            simulate_tnet(
                graph,
                {"instrs": [{"op": "Mul", "rd": 1, "rs1": 1, "rs2": 2}], "services": {"regs0": {"registers": {"0": 0}}}},
            )

    def test_malformed_instruction_is_rejected(self) -> None:
        with self.assertRaisesRegex(TestCPUReferenceError, "missing register id"):
            execute_testcpu_reference([{"op": "Add", "rd": 1, "rs1": 1}], {"0": 0})

    def test_invalid_register_id_is_rejected(self) -> None:
        graph = _testcpu_graph()

        with self.assertRaisesRegex(SimulationError, "out of range"):
            simulate_tnet(
                graph,
                {"instrs": [{"op": "MovImm", "rd": 32, "imm": 1}], "services": {"regs0": {"registers": {"0": 0}}}},
            )

    def test_writeback_without_commit_remains_rejected(self) -> None:
        source = """
        type Instr = {}
        type DecodedInstr = {}
        type Operands = {}
        type ExecResult = {}

        fn testcpu(instrs: Stream<Instr>) -> Stream<Ack> {
          instrs
            |> decode
            |> read_operands(regs0)
            |> execute_alu
            |> map_effect(fn committed => regs0.write(committed.rd, committed.value))
        }
        """

        with self.assertRaisesRegex(Exception, "RegFile.write requires Committed"):
            lower_program(parse_program(source), entry="testcpu")

    def test_speculative_regfile_write_remains_rejected(self) -> None:
        source = """
        type Instr = {}
        type DecodedInstr = {}
        type Operands = {}
        type ExecResult = {}

        fn testcpu(instrs: Stream<Instr>) -> Stream<Ack> {
          instrs
            |> decode
            |> read_operands(regs0)
            |> execute_alu
            |> map(fn r => speculative(r))
            |> map_effect(fn committed => regs0.write(committed.rd, committed.value))
        }
        """

        with self.assertRaisesRegex(Exception, "Speculative<T> cannot write architectural state"):
            lower_program(parse_program(source), entry="testcpu")

    def test_cli_activity_energy_generates_testcpu_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_energy"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "testcpu.inputs.json"),
                    "--activity",
                    "--energy",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            energy = json.loads((out_dir / "energy.json").read_text(encoding="utf-8"))
            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertIsNotNone(energy["energy_per_instruction"])
            self.assertIn("TestCPU Demonstrator:", report)

    def test_hdl_sim_path_is_passed_or_honestly_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_hdl"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "testcpu.inputs.json"),
                    "--hdl-sim",
                    "--equivalence",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "equivalence.json").read_text(encoding="utf-8"))
            self.assertIn(data["status"], {"passed", "skipped"})

    def test_yosys_synth_path_is_passed_or_honestly_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_synth"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu.trama"),
                    "--asic-flow",
                    "--synth",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "asic" / "reports" / "synthesis.json").read_text(encoding="utf-8"))
            self.assertIn(data["status"], {"syntax_passed", "synthesis_passed", "skipped"})

    def test_formal_status_is_honest_for_testcpu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_formal"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu.trama"),
                    "--formal",
                    "--formal-depth",
                    "2",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertIn(
                data["status"],
                {"passed", "incomplete", "failed", "skipped_tool_missing", "skipped_tool_incompatible", "inconclusive", "timeout"},
            )
            if data["status"] == "failed":
                self.assertTrue(data["failed_assertions"])
            elif data["status"] not in {"skipped_tool_missing", "skipped_tool_incompatible"}:
                self.assertEqual(data["failed_assertions"], [])


if __name__ == "__main__":
    unittest.main()
