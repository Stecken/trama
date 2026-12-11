from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.analysis import analyze_graph
from trama.cli import main
from trama.emit import emit_report, emit_sva, emit_systemverilog
from trama.hdl_sim import discover_hdl_simulator
from trama.lower import lower_program
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


def compile_example(name: str, entry: str | None = None):
    source = (ROOT / "examples" / name).read_text(encoding="utf-8")
    return lower_program(parse_program(source), entry=entry)


class AsyncComponentLibraryTests(unittest.TestCase):
    def test_buffer_node_emits_async_buffer_instance(self) -> None:
        graph = compile_example("event_pipeline.trama", entry="pipeline")
        top = emit_systemverilog(graph)

        self.assertIn("TRAMA_COMPONENT_INSTANCE: buffer_0_inst", top)
        self.assertIn("async_elastic_buffer #", top)

    def test_fork_node_emits_async_fork2_instance(self) -> None:
        graph = compile_example("fork.trama", entry="fork_example")
        top = emit_systemverilog(graph)

        self.assertIn("TRAMA_COMPONENT_INSTANCE: fork_0_inst", top)
        self.assertIn("async_fork2 #", top)
        self.assertIn("input wire [7:0] c0_ext_data", top)
        self.assertIn("output wire [15:0] c5_ext_data", top)
        self.assertIn("assign c0_data = c0_ext_data", top)
        self.assertIn("assign c5_ext_data = c5_data", top)

    def test_join_node_emits_async_join_instance(self) -> None:
        graph = compile_example("alu.trama", entry="execute")
        top = emit_systemverilog(graph)

        self.assertIn("TRAMA_COMPONENT_INSTANCE: join3_0_inst", top)
        self.assertIn("async_rendezvous #(.ARITY(3)", top)

    def test_merge_node_emits_async_merge_instance(self) -> None:
        graph = compile_example("merge.trama", entry="merge_example")
        top = emit_systemverilog(graph)

        self.assertIn("TRAMA_COMPONENT_INSTANCE: merge_0_inst", top)
        self.assertIn("async_merge2_transactional", top)

    def test_adjacent_merges_share_one_fifo_per_channel_at_declared_depth(self) -> None:
        graph = lower_program(parse_program("""
            fn trial(a: Stream<UInt<8>>, b: Stream<UInt<8>>, c: Stream<UInt<8>>) -> Stream<UInt<8>> {
              let ab = merge(a, b, policy=Fair)
              merge(ab, c, policy=PriorityRight)
            }
        """), entry="trial")
        for depth, channel in enumerate(graph.channels, start=1):
            channel.capacity = depth
        top = emit_systemverilog(graph)
        self.assertEqual(top.count("async_elastic_buffer #"), len(graph.channels))
        for channel in graph.channels:
            self.assertEqual(top.count(f".DEPTH({channel.capacity})) {channel.id}_fifo ("), 1)

    def test_report_lists_component_instances(self) -> None:
        graph = compile_example("merge.trama", entry="merge_example")
        report = emit_report(graph, analyze_graph(graph))

        self.assertIn("Async Component Library:", report)
        self.assertIn("components instantiated:", report)
        self.assertIn("merge_0_inst: async_merge2_transactional", report)
        self.assertIn("buffer_0_inst: async_elastic_buffer", report)
        self.assertIn("formal=merge_formal", report)

    def test_properties_include_component_traceability(self) -> None:
        graph = compile_example("merge.trama", entry="merge_example")
        sva = emit_sva(graph)

        self.assertIn("// component_instance: merge_0_inst", sva)
        self.assertIn("// component_type: async_merge2_transactional", sva)
        self.assertIn("// severity: assert", sva)

    def test_formal_harness_includes_component_targets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "fork.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            targets = (out_dir / "formal" / "component_targets.sv").read_text(encoding="utf-8")
            formal_json = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertIn("module buffer_formal", targets)
            self.assertIn("module fork_formal", targets)
            self.assertIn("module join_formal", targets)
            self.assertIn("module merge_formal", targets)
            self.assertIn("component_targets", formal_json["artifact_paths"])
            self.assertIn("fork_formal", formal_json["component_harnesses"])

    def test_cli_writes_async_component_library_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "merge"
            code = main([str(ROOT / "examples" / "merge.trama"), "-o", str(out_dir)])

            self.assertEqual(code, 0)
            bundle = (out_dir / "async_components.sv").read_text(encoding="utf-8")
            templates = (out_dir / "component_testbenches.sv").read_text(encoding="utf-8")
            self.assertIn("module async_buffer", bundle)
            self.assertIn("module async_merge2_priority", bundle)
            self.assertIn("module testcpu_request_core", bundle)
            self.assertIn("module tb_async_buffer_template", templates)
            self.assertIn("module tb_async_merge2_priority_template", templates)

    def test_testcpu_emits_request_edge_datapath(self) -> None:
        graph = compile_example("testcpu.trama", entry="testcpu")
        top = emit_systemverilog(graph)
        self.assertIn("input wire [58:0] c0_ext_data", top)
        self.assertIn("input wire reset_n", top)
        self.assertIn("testcpu_request_core testcpu_request_core_inst", top)

    def test_generated_hdl_compiles_when_simulator_is_available(self) -> None:
        if discover_hdl_simulator() is None:
            self.skipTest("no HDL simulator available")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"
            code = main(
                [
                    str(ROOT / "examples" / "fork.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "fork.inputs.json"),
                    "--hdl-sim",
                    "--equivalence",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "equivalence.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "passed", data)
            outputs = data["hdl_simulation_summary"]["observables"]["outputs"]
            self.assertEqual(outputs, {"output": [[2, 3], [3, 4]]})


if __name__ == "__main__":
    unittest.main()
