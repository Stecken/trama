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
    execute_testcpu_fixture_state,
    execute_testcpu_reference_state,
)


ROOT = Path(__file__).resolve().parents[1]


def _branch_graph():
    return lower_program(
        parse_program((ROOT / "examples" / "testcpu_branch.trama").read_text(encoding="utf-8")),
        entry="testcpu",
    )


def _branch_fixture() -> dict:
    return json.loads((ROOT / "examples" / "testcpu_branch.inputs.json").read_text(encoding="utf-8"))


class TestCPUControlFlowTests(unittest.TestCase):
    def test_branch_example_compiles(self) -> None:
        graph = _branch_graph()
        execute = next(node for node in graph.nodes if node.kind == "ExecuteAlu")

        self.assertEqual(graph.name, "testcpu")
        self.assertIn("testcpu.control_flow.v2.3", execute.metadata["semantic_versions"])

    def test_reference_pc_model_executes_jump_taken_and_not_taken_branch(self) -> None:
        fixture = _branch_fixture()
        state = execute_testcpu_fixture_state(fixture)

        self.assertEqual(state["final_pc"], 11)
        self.assertEqual(
            state["registers"],
            {"0": 0, "1": 5, "2": 5, "3": 6, "4": 10, "5": 16},
        )
        self.assertEqual([entry["pc"] for entry in state["pc_trace"]], [0, 1, 2, 5, 6, 7, 8, 10])
        self.assertEqual([entry["op"] for entry in state["branch_trace"]], ["Beq", "Bne", "Jump"])
        self.assertEqual([entry["taken"] for entry in state["branch_trace"]], [True, False, True])
        self.assertEqual(len(state["executed_instructions"]), 8)

    def test_branch_simulation_final_regs_and_pc_match_reference(self) -> None:
        graph = _branch_graph()
        fixture = _branch_fixture()
        result = simulate_tnet(graph, fixture, trace=True)

        self.assertTrue(result.quiesced)
        self.assertTrue(result.reference_match)
        self.assertTrue(result.pc_reference_match)
        self.assertEqual(result.outputs["output"], ["Ack"] * 8)
        self.assertEqual(result.final_pc, 11)
        self.assertEqual(
            result.final_register_state["regs0"],
            {"0": 0, "1": 5, "2": 5, "3": 6, "4": 10, "5": 16},
        )
        self.assertEqual(result.final_register_state, result.reference_final_register_state)
        self.assertEqual(len(result.pc_trace), 8)
        self.assertEqual(len(result.branch_decision_trace), 3)
        executed_ops = [entry["instr"]["op"] for entry in result.instruction_trace]
        self.assertEqual(executed_ops, ["MovImm", "MovImm", "Beq", "AddImm", "Bne", "AddImm", "Jump", "Add"])

    def test_report_and_properties_include_control_flow_obligations(self) -> None:
        graph = _branch_graph()
        sim = simulate_tnet(graph, _branch_fixture(), trace=True)
        report = analyze_graph(graph)
        report.simulation = sim
        text = emit_report(graph, report)
        sva = emit_sva(graph)

        self.assertIn("branches: 2", text)
        self.assertIn("branches taken: 1", text)
        self.assertIn("branches not taken: 1", text)
        self.assertIn("jumps: 1", text)
        self.assertIn("final PC: 11", text)
        self.assertIn("reference PC match: True", text)
        self.assertIn("BRANCH_DECISION_MATCHES_OPERANDS", sva)
        self.assertIn("PC_UPDATES_MATCH_REFERENCE", sva)
        self.assertIn("INVALID_BRANCH_TARGET_REJECTED", sva)
        self.assertIn("MAX_STEPS_PREVENTS_INFINITE_LOOP", sva)

    def test_activity_and_energy_work_for_branch_fixture(self) -> None:
        graph = _branch_graph()
        sim = simulate_tnet(graph, _branch_fixture(), trace=True)
        activity = evaluate_activity(graph, sim, "examples/testcpu_branch.trama", "testcpu")
        energy = estimate_energy(graph, activity, "examples/testcpu_branch.trama", "testcpu")

        self.assertEqual(activity["total_input_tokens"], 8)
        self.assertGreater(energy["estimated_total_energy_units"], 0)
        self.assertIsNotNone(energy["energy_per_instruction"])

    def test_invalid_branch_target_is_rejected(self) -> None:
        with self.assertRaisesRegex(TestCPUReferenceError, "branch target out of range"):
            execute_testcpu_reference_state([{"op": "Jump", "target": 2}], {}, {}, max_steps=4)

        with self.assertRaisesRegex(SimulationError, "branch target out of range"):
            simulate_tnet(
                _branch_graph(),
                {
                    "instrs": [{"op": "Jump", "target": 2}],
                    "services": {"regs0": {"registers": {"0": 0}}},
                    "max_steps": 4,
                },
            )

    def test_malformed_branch_is_rejected(self) -> None:
        with self.assertRaisesRegex(TestCPUReferenceError, "missing register id"):
            execute_testcpu_reference_state(
                [{"op": "Beq", "rs1": 1, "target": 0}],
                {},
                {},
                max_steps=4,
            )

    def test_infinite_loop_is_limited_by_max_steps(self) -> None:
        with self.assertRaisesRegex(TestCPUReferenceError, "max_steps reached"):
            execute_testcpu_reference_state(
                [{"op": "Jump", "target": 0}],
                {},
                {},
                max_steps=3,
            )

    def test_cli_simulates_branch_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_branch"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu_branch.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "testcpu_branch.inputs.json"),
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            simulation = json.loads((out_dir / "simulation.json").read_text(encoding="utf-8"))
            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertTrue(simulation["reference_match"])
            self.assertEqual(simulation["final_pc"], 11)
            self.assertIn("branch decision trace", report)


if __name__ == "__main__":
    unittest.main()
