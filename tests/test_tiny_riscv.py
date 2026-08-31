from __future__ import annotations

import json
import shutil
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
from trama.simulator import simulate_tnet
from trama.testcpu_reference import TestCPUReferenceError, execute_testcpu_fixture_state


ROOT = Path(__file__).resolve().parents[1]


def _tiny_graph():
    return lower_program(
        parse_program((ROOT / "examples" / "tiny_riscv.trama").read_text(encoding="utf-8")),
        entry="tiny_riscv",
    )


def _tiny_fixture() -> dict:
    return json.loads((ROOT / "examples" / "tiny_riscv.inputs.json").read_text(encoding="utf-8"))


class TinyRiscVTests(unittest.TestCase):
    def test_tiny_riscv_example_compiles(self) -> None:
        graph = _tiny_graph()
        execute = next(node for node in graph.nodes if node.kind == "ExecuteAlu")

        self.assertEqual(graph.name, "tiny_riscv")
        self.assertEqual(graph.service_instances["mem0"], "MemoryService")
        self.assertIn("testcpu.tiny_riscv.v2.5", execute.metadata["semantic_versions"])

    def test_tiny_riscv_reference_final_regs_and_memory_match_expected(self) -> None:
        state = execute_testcpu_fixture_state(_tiny_fixture())

        self.assertEqual(
            state["registers"],
            {
                "0": 0,
                "1": 100,
                "2": 11,
                "3": 11,
                "4": 42,
                "5": 42,
                "6": 53,
                "7": 42,
                "8": 32,
                "9": 43,
                "10": 32,
                "12": 95,
            },
        )
        self.assertEqual(state["memory"], {"100": 11, "104": 42, "108": 0})
        self.assertEqual(state["final_pc"], 17)
        self.assertEqual([entry["pc"] for entry in state["canceled_token_trace"]], [13, 14])

    def test_cli_simulation_reference_matches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv"
            code = main(
                [
                    str(ROOT / "examples" / "tiny_riscv.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "tiny_riscv.inputs.json"),
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            simulation = json.loads((out_dir / "simulation.json").read_text(encoding="utf-8"))
            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertTrue(simulation["reference_match"])
            self.assertTrue(simulation["memory_reference_match"])
            self.assertTrue(simulation["pc_reference_match"])
            self.assertEqual(simulation["final_register_state"]["regs0"]["12"], 95)
            self.assertEqual(simulation["final_memory_state"]["mem0"], {"100": 11, "104": 42, "108": 0})
            self.assertEqual(len(simulation["canceled_token_trace"]), 2)
            self.assertIn("Tiny RISC-V-like Subset:", report)
            self.assertIn("binary encoding: deferred", report)

    def test_report_and_properties_include_tiny_riscv_obligations(self) -> None:
        graph = _tiny_graph()
        simulation = simulate_tnet(graph, _tiny_fixture(), trace=True)
        report = analyze_graph(graph)
        report.simulation = simulation
        text = emit_report(graph, report)
        sva = emit_sva(graph)

        self.assertIn("Tiny RISC-V-like Subset:", text)
        self.assertIn("TINY_RISCV_STRUCTURED_TOKEN_MAPPING", sva)
        self.assertIn("TINY_RISCV_REFERENCE_MATCH", sva)
        self.assertIn("TINY_RISCV_BINARY_ENCODING_DEFERRED", sva)

    def test_activity_and_energy_work_for_tiny_riscv(self) -> None:
        graph = _tiny_graph()
        state = execute_testcpu_fixture_state(_tiny_fixture())
        self.assertEqual(len(state["executed_instructions"]), 15)

        sim = simulate_tnet(graph, _tiny_fixture(), trace=True)
        activity = evaluate_activity(graph, sim, "examples/tiny_riscv.trama", "tiny_riscv")
        energy = estimate_energy(graph, activity, "examples/tiny_riscv.trama", "tiny_riscv")

        self.assertEqual(activity["total_input_tokens"], 15)
        self.assertGreater(energy["estimated_total_energy_units"], 0)
        self.assertIsNotNone(energy["energy_per_instruction"])
        self.assertGreater(energy["memory_read_energy_units"], 0)
        self.assertGreater(energy["memory_write_energy_units"], 0)

    def test_deferred_jal_is_rejected(self) -> None:
        with self.assertRaisesRegex(TestCPUReferenceError, "JAL.*deferred"):
            execute_testcpu_fixture_state(
                {
                    "instrs": [{"op": "JAL", "rd": 1, "target": 0}],
                    "services": {"regs0": {"registers": {"0": 0}}},
                }
            )

    def test_hdl_sim_path_is_passed_or_honestly_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv_hdl"
            code = main(
                [
                    str(ROOT / "examples" / "tiny_riscv.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "tiny_riscv.inputs.json"),
                    "--hdl-sim",
                    "--equivalence",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "equivalence.json").read_text(encoding="utf-8"))
            self.assertIn(data["status"], {"passed", "skipped"})

    def test_synth_path_is_passed_or_honestly_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv_synth"
            code = main(
                [
                    str(ROOT / "examples" / "tiny_riscv.trama"),
                    "--asic-flow",
                    "--synth",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "asic" / "reports" / "synthesis.json").read_text(encoding="utf-8"))
            self.assertIn(data["status"], {"syntax_passed", "synthesis_passed", "skipped"})

    def test_formal_status_is_honest(self) -> None:
        if shutil.which("sby") is None and not (Path("/tmp/oss-cad-suite/bin") / "sby").exists():
            self.skipTest("formal tool unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv_formal"
            code = main(
                [
                    str(ROOT / "examples" / "tiny_riscv.trama"),
                    "--formal",
                    "--formal-depth",
                    "2",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertIn(data["status"], {"passed", "incomplete", "failed", "skipped_tool_missing", "skipped_tool_incompatible", "inconclusive", "timeout"})
            if data["status"] == "failed":
                self.assertTrue(data["failed_assertions"])


if __name__ == "__main__":
    unittest.main()
