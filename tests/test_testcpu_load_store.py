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


def _graph():
    return lower_program(
        parse_program((ROOT / "examples" / "testcpu_load_store.trama").read_text(encoding="utf-8")),
        entry="testcpu",
    )


def _fixture() -> dict:
    return json.loads((ROOT / "examples" / "testcpu_load_store.inputs.json").read_text(encoding="utf-8"))


class TestCPULoadStoreTests(unittest.TestCase):
    def test_load_store_example_compiles(self) -> None:
        graph = _graph()
        execute = next(node for node in graph.nodes if node.kind == "ExecuteAlu")
        writeback = next(node for node in graph.nodes if node.kind == "ServiceCall")

        self.assertEqual(graph.service_instances, {"mem0": "MemoryService", "regs0": "RegFile"})
        self.assertIn("testcpu.load_store.v2.2", execute.metadata["semantic_versions"])
        self.assertIn("testcpu.load_store_writeback.v2.2", writeback.metadata["semantic_versions"])
        self.assertEqual(execute.metadata["memory_service_id"], "mem0")

    def test_load_store_program_matches_reference(self) -> None:
        graph = _graph()
        fixture = _fixture()
        result = simulate_tnet(graph, fixture, trace=True)
        reference = execute_testcpu_fixture_state(fixture)

        self.assertTrue(result.quiesced)
        self.assertTrue(result.reference_match)
        self.assertTrue(result.memory_reference_match)
        self.assertEqual(result.outputs["output"], ["Ack"] * 6)
        self.assertEqual(
            result.final_register_state["regs0"],
            {"0": 0, "1": 100, "2": 11, "3": 42, "4": 42, "5": 53},
        )
        self.assertEqual(result.final_memory_state["mem0"], {"100": 11, "104": 42})
        self.assertEqual(result.final_register_state["regs0"], reference["registers"])
        self.assertEqual(result.final_memory_state["mem0"], reference["memory"])
        self.assertEqual(len(result.load_trace), 2)
        self.assertEqual(len(result.store_trace), 1)
        self.assertEqual(len(result.memory_read_trace), 2)
        self.assertEqual(len(result.memory_write_trace), 1)
        self.assertEqual(result.effective_address_trace[0]["effective_address"], 100)

    def test_supported_load_store_reference_ops(self) -> None:
        state = execute_testcpu_reference_state(
            [
                {"op": "MovImm", "rd": 1, "imm": 0},
                {"op": "Load", "rd": 2, "base": 1, "offset": 16},
                {"op": "Store", "rs": 2, "base": 1, "offset": 20},
            ],
            {"0": 0},
            {"16": 99},
        )

        self.assertEqual(state["registers"], {"0": 0, "1": 0, "2": 99})
        self.assertEqual(state["memory"], {"16": 99, "20": 99})

    def test_report_and_properties_include_load_store_obligations(self) -> None:
        graph = _graph()
        sim = simulate_tnet(graph, _fixture(), trace=True)
        report = analyze_graph(graph)
        report.simulation = sim
        text = emit_report(graph, report)
        sva = emit_sva(graph)

        self.assertIn("TestCPU Demonstrator:", text)
        self.assertIn("memory reads: 2", text)
        self.assertIn("memory writes: 1", text)
        self.assertIn("memory reference match: True", text)
        self.assertIn("Memory Service:", text)
        self.assertIn("LOAD_READS_MEMORY_BEFORE_WRITEBACK", sva)
        self.assertIn("STORE_REQUIRES_COMMITTED_VALUE", sva)
        self.assertIn("MEMORY_STATE_MATCHES_REFERENCE", sva)

    def test_activity_and_energy_include_memory_contribution(self) -> None:
        graph = _graph()
        sim = simulate_tnet(graph, _fixture(), trace=True)
        activity = evaluate_activity(graph, sim, "examples/testcpu_load_store.trama", "testcpu")
        energy = estimate_energy(graph, activity, "examples/testcpu_load_store.trama", "testcpu")

        self.assertEqual(activity["memory_reads"], 2)
        self.assertEqual(activity["memory_writes"], 1)
        self.assertGreater(energy["memory_read_energy_units"], 0)
        self.assertGreater(energy["memory_write_energy_units"], 0)
        self.assertIsNotNone(energy["energy_per_instruction"])

    def test_cli_activity_energy_generates_load_store_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_load_store_energy"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu_load_store.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "testcpu_load_store.inputs.json"),
                    "--activity",
                    "--energy",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            simulation = json.loads((out_dir / "simulation.json").read_text(encoding="utf-8"))
            energy = json.loads((out_dir / "energy.json").read_text(encoding="utf-8"))
            self.assertTrue(simulation["reference_match"])
            self.assertEqual(simulation["final_memory_state"]["mem0"]["104"], 42)
            self.assertGreater(energy["memory_write_energy_units"], 0)

    def test_invalid_load_store_alignment_is_rejected(self) -> None:
        graph = _graph()
        fixture = {
            "instrs": [
                {"op": "MovImm", "rd": 1, "imm": 100},
                {"op": "Load", "rd": 2, "base": 1, "offset": 2},
            ],
            "services": {"regs0": {"registers": {"0": 0}}, "mem0": {"memory": {}}},
        }

        with self.assertRaisesRegex(SimulationError, "4-byte aligned"):
            simulate_tnet(graph, fixture)

    def test_unknown_memory_op_is_rejected(self) -> None:
        with self.assertRaisesRegex(TestCPUReferenceError, "unknown instruction op"):
            execute_testcpu_reference_state([{"op": "LoadByte", "rd": 1, "base": 0, "offset": 0}], {}, {})

    def test_store_without_committed_value_remains_rejected(self) -> None:
        source = """
        fn bad(values: Stream<UInt<32>>, mem0: MemoryService) -> Stream<Ack> {
          values |> map_effect(fn value => mem0.write(4, value))
        }
        """

        with self.assertRaisesRegex(Exception, "MemoryService.write requires Committed"):
            lower_program(parse_program(source), entry="bad")

    def test_hdl_sim_path_is_passed_or_honestly_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_load_store_hdl"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu_load_store.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "testcpu_load_store.inputs.json"),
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
            out_dir = Path(tmp) / "testcpu_load_store_synth"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu_load_store.trama"),
                    "--asic-flow",
                    "--synth",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "asic" / "reports" / "synthesis.json").read_text(encoding="utf-8"))
            self.assertIn(data["status"], {"syntax_passed", "synthesis_passed", "skipped"})

    def test_formal_status_is_honest_for_load_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_load_store_formal"
            code = main(
                [
                    str(ROOT / "examples" / "testcpu_load_store.trama"),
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


if __name__ == "__main__":
    unittest.main()
