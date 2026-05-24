from __future__ import annotations

import unittest
from pathlib import Path

from trama.analysis import analyze_graph
from trama.emit import emit_report, emit_sva
from trama.lower import lower_program
from trama.parser import parse_program
from trama.simulator import simulate_tnet


ROOT = Path(__file__).resolve().parents[1]


def compile_source(source: str, entry: str):
    return lower_program(parse_program(source), entry=entry)


class SpeculativeCommitTests(unittest.TestCase):
    def test_commit_writeback_example_compiles(self) -> None:
        source = (ROOT / "examples" / "commit_writeback.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="writeback")

        self.assertEqual(graph.service_instances, {"regs0": "RegFile"})
        self.assertEqual(
            [node.kind for node in graph.nodes],
            ["Input", "SpeculativeTag", "Commit", "ServiceCall", "Output"],
        )
        service = next(node for node in graph.nodes if node.kind == "ServiceCall")
        self.assertEqual(service.metadata["semantics"], "regfile.write.v0.7")
        self.assertEqual(service.metadata["input_value_state"], "committed")
        self.assertTrue(service.metadata["architectural_state"])

    def test_commit_writeback_simulation_updates_regfile(self) -> None:
        graph = compile_source(
            """
            fn writeback(input: Stream<UInt<32>>) -> Stream<Ack> {
              input
                |> map(fn x => speculative(x))
                |> commit_in_order
                |> map_effect(fn v => regs0.write(1, v))
            }
            """,
            "writeback",
        )
        result = simulate_tnet(
            graph,
            {
                "input": [10, 20, 30],
                "services": {"regs0": {"registers": {"1": 0}}},
            },
            trace=True,
        )

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], ["Ack", "Ack", "Ack"])
        self.assertEqual(result.final_register_state["regs0"]["1"], 30)
        self.assertEqual(result.regfile_call_trace[-1]["value"], 30)
        self.assertEqual(result.commit_trace[-1]["output_state"], "committed")

    def test_report_includes_speculative_committed_discipline(self) -> None:
        source = (ROOT / "examples" / "commit_writeback.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="writeback")
        report = emit_report(graph, analyze_graph(graph))

        self.assertIn("Speculative/Committed Discipline:", report)
        self.assertIn("speculative_tag_0", report)
        self.assertIn("commit_in_order_0", report)
        self.assertIn("architectural state services:", report)
        self.assertIn("regs0", report)
        self.assertIn("REGFILE_WRITE_REQUIRES_COMMITTED_VALUE", report)

    def test_properties_include_commit_and_regfile_obligations(self) -> None:
        source = (ROOT / "examples" / "commit_writeback.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="writeback")
        sva = emit_sva(graph)

        self.assertIn("// TRAMA_OBLIGATION: COMMIT_CONSUMES_SPECULATIVE", sva)
        self.assertIn("// TRAMA_OBLIGATION: COMMIT_PRODUCES_COMMITTED", sva)
        self.assertIn("// TRAMA_OBLIGATION: REGFILE_WRITE_REQUIRES_COMMITTED_VALUE", sva)
        self.assertIn("// operator: regfile.write.v0.7", sva)
        self.assertIn("// service_id: regs0", sva)

    def test_regfile_read_returns_current_committed_state(self) -> None:
        source = (ROOT / "examples" / "regfile.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="read_reg")
        result = simulate_tnet(
            graph,
            {"input": [0], "services": {"regs0": {"registers": {"1": 42}}}},
        )

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs["output"], [42])
        self.assertEqual(result.regfile_call_trace[0]["method"], "read")

    def test_speculative_write_rejected_example_fails(self) -> None:
        source = (ROOT / "examples" / "speculative_write_rejected.trama").read_text(encoding="utf-8")

        with self.assertRaisesRegex(Exception, "Speculative<T> cannot write architectural state"):
            lower_program(parse_program(source), entry="bad")

    def test_plain_uint_write_to_regfile_is_rejected(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>) -> Stream<Ack> {
          input |> map_effect(fn v => regs0.write(1, v))
        }
        """

        with self.assertRaisesRegex(Exception, "RegFile.write requires Committed"):
            lower_program(parse_program(source), entry="bad")

    def test_architectural_state_write_inside_pure_map_is_rejected(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>) -> Stream<UInt<32>> {
          input |> map(fn v => regs0.write(1, v))
        }
        """

        with self.assertRaisesRegex(Exception, "service call inside pure map"):
            lower_program(parse_program(source), entry="bad")

    def test_commit_in_order_cannot_be_applied_twice(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>) -> Stream<Committed<UInt<32>>> {
          input
            |> map(fn x => speculative(x))
            |> commit_in_order
            |> commit_in_order
        }
        """

        with self.assertRaisesRegex(Exception, "already Committed"):
            lower_program(parse_program(source), entry="bad")

    def test_commit_in_order_cannot_be_skipped_before_regfile_write(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>) -> Stream<Ack> {
          input
            |> map(fn x => speculative(x))
            |> map_effect(fn v => regs0.write(1, v))
        }
        """

        with self.assertRaisesRegex(Exception, "Speculative<T> cannot write architectural state"):
            lower_program(parse_program(source), entry="bad")

    def test_committed_stream_cannot_be_silently_discarded(self) -> None:
        source = """
        fn bad(input: Stream<UInt<32>>) -> Stream<UInt<32>> {
          let (left, right) = fork(input)
          let committed = left
            |> map(fn x => speculative(x))
            |> commit_in_order
          right |> map(fn x => x)
        }
        """

        with self.assertRaisesRegex(Exception, "produced but never consumed"):
            lower_program(parse_program(source), entry="bad")


if __name__ == "__main__":
    unittest.main()
