from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.analysis import analyze_graph
from trama.cli import main
from trama.emit import emit_report, emit_sva
from trama.lower import lower_program
from trama.parser import parse_program
from trama.simulator import SimulationError, simulate_tnet
from trama.testcpu_commit import CommitWindow
from trama.testcpu_reference import (
    TestCPUReferenceError, execute_testcpu_fixture_state, execute_testcpu_reference_state,
    read_testcpu_operands,
)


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

    def test_mixed_pipeline_cancels_the_two_fetched_stores(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "testcpu_load_store.trama").read_text(encoding="utf-8")),
            entry="testcpu",
        )
        fixture = json.loads((ROOT / "examples" / "testcpu_mixed.inputs.json").read_text(encoding="utf-8"))
        result = simulate_tnet(graph, fixture)

        self.assertTrue(result.reference_match)
        self.assertEqual([entry["pc"] for entry in result.pc_trace], [0, 1, 2, 3, 6, 7, 8])
        self.assertEqual([entry["pc"] for entry in result.pipeline_canceled_token_trace], [4, 9])
        self.assertEqual(result.final_memory_state["mem0"], {"0": 7, "4": 8})
        self.assertEqual([entry["value"] for entry in result.memory_write_trace], [7, 8])
        committed = {entry["value"]["fetch_id"] for entry in result.commit_trace}
        self.assertTrue(committed.isdisjoint(entry["fetch_id"] for entry in result.pipeline_canceled_token_trace))

    def test_backward_redirect_can_refetch_a_canceled_pc(self) -> None:
        result = simulate_tnet(_flush_graph(), {"instrs": [
            {"op": "MovImm", "rd": 1, "imm": 2},
            {"op": "AddImm", "rd": 1, "rs1": 1, "imm": -1},
            {"op": "Bne", "rs1": 1, "rs2": 0, "target": 1},
            {"op": "MovImm", "rd": 2, "imm": 7},
        ]})

        self.assertTrue(result.reference_match)
        self.assertEqual([entry["pc"] for entry in result.pc_trace], [0, 1, 2, 1, 2, 3])
        canceled, = result.pipeline_canceled_token_trace
        committed = result.commit_trace[-1]["value"]
        self.assertEqual(canceled["pc"], committed["pc"])
        self.assertNotEqual(canceled["fetch_id"], committed["fetch_id"])

    def test_retirement_authorization_rejects_stale_and_out_of_order_fetch_ids(self) -> None:
        window = CommitWindow().fetch(4).fetch(9)
        self.assertIsNone(window.commit(9))
        self.assertIsNone(window.retire(4, True))
        committed = window.commit(4)
        self.assertIsNone(committed.commit(4))
        redirected, canceled = committed.retire(4, True)
        self.assertEqual(canceled, 9)
        self.assertIsNone(redirected.fetch(9))
        replacement = redirected.fetch(13)
        self.assertIsNone(replacement.commit(9))
        self.assertIsNotNone(replacement.commit(13))

    def test_reference_detects_a_wrong_pipeline_branch_decision(self) -> None:
        def corrupt_beq(decoded, registers):
            operands = read_testcpu_operands(decoded, registers)
            if decoded["op"] == "Beq":
                operands["rs2_value"] ^= 1
            return operands

        with patch("trama.simulator.read_testcpu_operands", side_effect=corrupt_beq):
            result = simulate_tnet(_flush_graph(), _flush_fixture())

        self.assertTrue(result.quiesced)
        self.assertFalse(result.pc_reference_match)
        self.assertFalse(result.reference_match)
        self.assertEqual([entry["pc"] for entry in result.pc_trace], [0, 1, 2, 3, 4, 5, 7])

    def test_partial_run_reports_the_observed_pc(self) -> None:
        result = simulate_tnet(_flush_graph(), _flush_fixture(), max_steps=1)

        self.assertTrue(result.max_steps_reached)
        self.assertEqual(result.final_pc, 0)
        self.assertEqual(result.reference_final_pc, 8)
        self.assertFalse(result.pc_reference_match)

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
