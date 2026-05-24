from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.cli import main
from trama.effects import EffectsError, validate_effects_and_services
from trama.emit import emit_report, emit_sva
from trama.lower import lower_program
from trama.model import Graph, Node
from trama.parser import parse_program
from trama.simulator import SimulationError, simulate_tnet


ROOT = Path(__file__).resolve().parents[1]


def _memory_graph() -> Graph:
    return lower_program(
        parse_program((ROOT / "examples" / "memory_service.trama").read_text(encoding="utf-8")),
        entry="memory_service",
    )


def _memory_fixture() -> dict:
    return json.loads((ROOT / "examples" / "memory_service.inputs.json").read_text(encoding="utf-8"))


class MemoryServiceTests(unittest.TestCase):
    def test_memory_service_example_compiles(self) -> None:
        graph = _memory_graph()
        services = [node for node in graph.nodes if node.kind == "ServiceCall"]

        self.assertEqual(graph.service_instances, {"mem0": "MemoryService"})
        self.assertEqual([node.metadata["method"] for node in services], ["read", "write"])
        self.assertIn("memory.read.v2.1", services[0].metadata["semantic_versions"])
        self.assertIn("memory.write.v2.1", services[1].metadata["semantic_versions"])
        self.assertEqual(services[1].metadata["requires_value_state"], "committed")

    def test_memory_read_write_simulation_updates_final_state(self) -> None:
        result = simulate_tnet(_memory_graph(), _memory_fixture(), trace=True)

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], ["Ack", "Ack"])
        self.assertEqual(result.memory_read_trace[0]["address"], 0)
        self.assertEqual(result.memory_read_trace[0]["value"], 42)
        self.assertEqual(result.memory_read_trace[1]["address"], 4)
        self.assertEqual(result.memory_read_trace[1]["value"], 7)
        self.assertEqual(result.final_memory_state["mem0"], {"0": 42, "4": 7, "8": 7})
        self.assertEqual(len(result.memory_write_trace), 2)

    def test_report_and_properties_include_memory_obligations(self) -> None:
        graph = _memory_graph()
        report = analyze_graph(graph)
        report.simulation = simulate_tnet(graph, _memory_fixture(), trace=True)
        text = emit_report(graph, report)
        sva = emit_sva(graph)

        self.assertIn("Memory Service:", text)
        self.assertIn("memory services used: mem0", text)
        self.assertIn("memory reads: 2", text)
        self.assertIn("memory writes: 2", text)
        self.assertIn("final memory state:", text)
        self.assertIn("MEMORY_WRITE_REQUIRES_COMMITTED", text)
        self.assertIn("// TRAMA_OBLIGATION: MEMORY_READ_RETURNS_CURRENT_STATE", sva)
        self.assertIn("// TRAMA_OBLIGATION: MEMORY_ADDRESS_ALIGNED", sva)
        self.assertIn("// service_id: mem0", sva)

    def test_cli_generates_memory_service_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "memory_service"
            code = main(
                [
                    str(ROOT / "examples" / "memory_service.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "memory_service.inputs.json"),
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            simulation = json.loads((out_dir / "simulation.json").read_text(encoding="utf-8"))
            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertEqual(simulation["final_memory_state"]["mem0"]["8"], 7)
            self.assertIn("Memory Service:", report)

    def test_plain_memory_write_is_rejected(self) -> None:
        source = (ROOT / "examples" / "memory_write_rejected.trama").read_text(encoding="utf-8")

        with self.assertRaisesRegex(Exception, "MemoryService.write requires Committed"):
            lower_program(parse_program(source), entry="memory_write_rejected")

    def test_speculative_memory_write_is_rejected(self) -> None:
        source = """
        fn bad(values: Stream<UInt<32>>) -> Stream<Ack> {
          values
            |> map(fn value => speculative(value))
            |> map_effect(fn value => mem0.write(8, value))
        }
        """

        with self.assertRaisesRegex(Exception, "Speculative<T> cannot write MemoryService state"):
            lower_program(parse_program(source), entry="bad")

    def test_unaligned_memory_address_is_rejected(self) -> None:
        source = """
        fn bad(addrs: Stream<UInt<32>>) -> Stream<UInt<32>> {
          addrs |> map_effect(fn addr => mem0.read(2))
        }
        """

        with self.assertRaisesRegex(Exception, "4-byte aligned"):
            lower_program(parse_program(source), entry="bad")

    def test_unaligned_dynamic_memory_address_is_reported_by_simulator(self) -> None:
        source = """
        fn bad(addrs: Stream<UInt<32>>) -> Stream<UInt<32>> {
          addrs |> map_effect(fn addr => mem0.read(addr))
        }
        """
        graph = lower_program(parse_program(source), entry="bad")

        with self.assertRaisesRegex(SimulationError, "4-byte aligned"):
            simulate_tnet(graph, {"addrs": [2]})

    def test_service_call_without_service_id_is_rejected(self) -> None:
        graph = Graph(
            "bad_memory",
            "bad_memory",
            [],
            [
                Node(
                    "service_call_0",
                    "ServiceCall",
                    "service_call_0",
                    ["in"],
                    ["out"],
                    {
                        "service_type": "MemoryService",
                        "method": "read",
                        "effect_type": "Effect<UInt<32>>",
                        "ordering_domain": "service:mem0",
                        "address": 0,
                        "address_source": "constant",
                    },
                )
            ],
            [],
            service_instances={"mem0": "MemoryService"},
        )

        with self.assertRaisesRegex(EffectsError, "service_id"):
            validate_effects_and_services(graph)


if __name__ == "__main__":
    unittest.main()
