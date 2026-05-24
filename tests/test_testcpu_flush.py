from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.cli import main
from trama.emit import emit_report, emit_sva
from trama.lower import lower_program
from trama.parser import parse_program
from trama.simulator import SimulationError, simulate_tnet
from trama.testcpu_reference import TestCPUReferenceError, execute_testcpu_fixture_state, execute_testcpu_reference_state


ROOT = Path(__file__).resolve().parents[1]


def _flush_graph():
    return lower_program(
        parse_program((ROOT / "examples" / "testcpu_flush.trama").read_text(encoding="utf-8")),
        entry="testcpu",
    )


def _flush_fixture() -> dict:
    return json.loads((ROOT / "examples" / "testcpu_flush.inputs.json").read_text(encoding="utf-8"))


class TestCPUFlushTests(unittest.TestCase):
    def test_flush_example_compiles(self) -> None:
        graph = _flush_graph()
        commit = next(node for node in graph.nodes if node.kind == "Commit")

        self.assertIn("testcpu.flush_rollback.v2.4", commit.metadata["semantic_versions"])

    def test_reference_flush_trace_cancels_wrong_path_tokens(self) -> None:
        state = execute_testcpu_fixture_state(_flush_fixture())

        self.assertEqual(state["final_pc"], 8)
        self.assertEqual(state["registers"], {"0": 0, "1": 7, "2": 8, "3": 15})
        self.assertEqual([entry["pc"] for entry in state["pc_trace"]], [0, 1, 4, 5, 7])
        self.assertEqual([entry["canceled_pcs"] for entry in state["flush_trace"]], [[2, 3], [6]])
        self.assertEqual([entry["pc"] for entry in state["canceled_token_trace"]], [2, 3, 6])
        self.assertEqual(len(state["rollback_trace"]), 2)
        self.assertTrue(state["architectural_state_safety"]["arch_state_only_changes_after_commit"])

    def test_simulation_flush_state_matches_reference(self) -> None:
        graph = _flush_graph()
        result = simulate_tnet(graph, _flush_fixture(), trace=True)

        self.assertTrue(result.quiesced)
        self.assertTrue(result.reference_match)
        self.assertEqual(result.outputs["output"], ["Ack"] * 5)
        self.assertEqual(result.final_register_state["regs0"], {"0": 0, "1": 7, "2": 8, "3": 15})
        self.assertEqual([entry["pc"] for entry in result.canceled_token_trace], [2, 3, 6])
        self.assertEqual(len(result.flush_trace), 2)
        self.assertEqual(len(result.rollback_trace), 2)
        self.assertEqual(result.architectural_state_safety["canceled_token_commits"], 0)
        self.assertEqual(result.architectural_state_safety["committed_rollbacks"], 0)
        self.assertTrue(result.architectural_state_safety["arch_state_only_changes_after_commit"])

    def test_report_and_properties_include_flush_obligations(self) -> None:
        graph = _flush_graph()
        sim = simulate_tnet(graph, _flush_fixture(), trace=True)
        report = analyze_graph(graph)
        report.simulation = sim
        text = emit_report(graph, report)
        sva = emit_sva(graph)

        self.assertIn("Flush/Rollback:", text)
        self.assertIn("flush events: 2", text)
        self.assertIn("canceled tokens: 3", text)
        self.assertIn("architectural state safety: passed", text)
        self.assertIn("CANCELED_TOKEN_CANNOT_COMMIT", sva)
        self.assertIn("COMMITTED_TOKEN_CANNOT_ROLLBACK", sva)
        self.assertIn("FLUSH_REACHES_SPECULATIVE_TOKENS", sva)
        self.assertIn("ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT", sva)

    def test_canceled_speculative_write_does_not_update_regfile(self) -> None:
        result = simulate_tnet(_flush_graph(), _flush_fixture(), trace=True)

        self.assertEqual(result.final_register_state["regs0"].get("1"), 7)
        self.assertEqual(result.final_register_state["regs0"].get("2"), 8)
        self.assertEqual(result.final_register_state["regs0"].get("3"), 15)

    def test_canceled_token_cannot_enter_commit(self) -> None:
        graph = _flush_graph()

        with self.assertRaisesRegex(SimulationError, "canceled speculative value cannot commit"):
            simulate_tnet(
                graph,
                {
                    "instrs": [
                        {
                            "op": "MovImm",
                            "rd": 1,
                            "imm": 99,
                            "canceled": True,
                            "cancel_reason": "test canceled token",
                        }
                    ],
                    "services": {"regs0": {"registers": {"0": 0}}},
                },
            )

    def test_committed_token_cannot_be_canceled(self) -> None:
        program = [
            {"op": "MovImm", "rd": 1, "imm": 7},
            {"op": "Jump", "target": 3},
            {"op": "MovImm", "rd": 2, "imm": 9},
        ]

        with self.assertRaisesRegex(TestCPUReferenceError, "committed token cannot be rolled back"):
            execute_testcpu_reference_state(
                program,
                {},
                {},
                max_steps=8,
                explicit_flush_events=[{"trigger_pc": 1, "cancel_pcs": [0]}],
            )

    def test_flush_without_boundary_is_rejected(self) -> None:
        with self.assertRaisesRegex(TestCPUReferenceError, "flush event requires a taken branch/jump boundary"):
            execute_testcpu_reference_state(
                [{"op": "MovImm", "rd": 1, "imm": 7}],
                {},
                {},
                max_steps=4,
                explicit_flush_events=[{"trigger_pc": 0, "cancel_pcs": []}],
            )

    def test_cli_simulates_flush_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_flush"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu_flush.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "testcpu_flush.inputs.json"),
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            simulation = json.loads((out_dir / "simulation.json").read_text(encoding="utf-8"))
            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertTrue(simulation["reference_match"])
            self.assertEqual(len(simulation["canceled_token_trace"]), 3)
            self.assertIn("Flush/Rollback:", report)


if __name__ == "__main__":
    unittest.main()
