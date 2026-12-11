from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.cli import main
from trama.lower import lower_program
from trama.simulator import simulate_tnet
from trama.source_parser import parse_source_program
from trama.source_types import TypeCheckError, typecheck_source_program


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples" / "source"


class SourceLanguageTests(unittest.TestCase):
    def test_scalar_dataflow_matches_the_rtl_spec_for_every_input_word(self) -> None:
        source = (ROOT / "examples" / "scalar_dataflow.trama").read_text(encoding="utf-8")
        program = parse_source_program(source)
        graph = lower_program(program.legacy_program, entry="scalar_dataflow")
        result = simulate_tnet(graph, {"input": list(range(256))}, max_steps=2048)

        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs, {"output": [[(word + 1) & 0xFF, word ^ 3] for word in range(1, 256)]})

    def test_compound_unsigned_map_preserves_operand_order_and_width(self) -> None:
        program = parse_source_program("""
            fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> {
                input |> map(fn x => ((3 - x) * (x + 2)) ^ 7)
            }
        """)
        graph = lower_program(program.legacy_program, entry="trial")
        result = simulate_tnet(graph, {"input": [0, 3, 4, 255]})
        self.assertTrue(result.quiesced)
        self.assertEqual(result.outputs, {"output": [1, 7, 253, 3]})

    def test_named_scalar_map_uses_the_declared_body_or_supplied_function(self) -> None:
        program = parse_source_program("""
            fn flip(word: UInt<8>) -> UInt<8> pure { 255 - word }
            fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> { input |> map(flip) }
        """)
        graph = lower_program(program.legacy_program, entry="trial")
        fixture = {"input": [0, 128, 255]}
        self.assertEqual(simulate_tnet(graph, fixture).outputs["output"], [255, 127, 0])
        custom = simulate_tnet(graph, fixture, functions={"flip": lambda word: word})
        self.assertEqual(custom.outputs["output"], fixture["input"])

    def test_stateful_unsigned_expressions_use_the_previous_state_and_wrap(self) -> None:
        inputs = [2, 250, 7, 255, 13, 0]
        def update(state, word):
            return (((state + word) * 3) ^ (word - state)) % 256

        scan = []
        state = 250
        for word in inputs:
            state = update(state, word)
            scan.append(state)
        for operator, expected in (
            ("scan(init=250", scan), ("feedback(init=250, limit=6", scan),
            ("reduce(size=3", [update(update(a, b), c) for a, b, c in (inputs[:3], inputs[3:])]),
            ("reduce(size=1", inputs),
        ):
            with self.subTest(operator=operator):
                program = parse_source_program(
                    "fn trial(input: Stream<UInt<8>>) -> Stream<UInt<8>> { input |> "
                    + operator + ", fn=fn (s, x) => ((s + x) * 3) ^ (x - s)) }"
                )
                graph = lower_program(program.legacy_program, entry="trial")
                self.assertEqual(simulate_tnet(graph, {"input": inputs}).outputs["output"], expected)

    def test_modular_predicates_on_both_sides_of_a_comparison(self) -> None:
        source = parse_source_program("""
            fn wraps(x: UInt<8>) -> Bool pure { x + 25 < x }
            fn trial(input: Stream<UInt<8>>) -> Stream<Bool> {
                input |> filter(wraps) |> map(fn x => (x + 1) * 3 < (x ^ 128))
            }
        """)
        graph = lower_program(source.legacy_program, entry="trial")
        fixture = {"input": list(range(256))}
        expected = [((x + 1) * 3) % 256 < (x ^ 128) for x in range(231, 256)]
        self.assertEqual(simulate_tnet(graph, fixture, max_steps=3000).outputs["output"], expected)
        override = simulate_tnet(graph, fixture, predicates={"wraps": lambda x: x == 0}, max_steps=3000)
        self.assertEqual(override.outputs["output"], [True])

    def test_parser_reads_type_and_function_declarations(self) -> None:
        program = parse_source_program(
            (SOURCE / "execute.trama").read_text(encoding="utf-8"),
            filename=str(SOURCE / "execute.trama"),
        )

        self.assertIn("Op", [item.name for item in program.types])
        self.assertIn("alu", program.functions)
        self.assertIn("execute", program.functions)
        self.assertEqual(program.functions["execute"].body.kind, "pipeline")

    def test_typechecker_accepts_execute_and_event_pipeline(self) -> None:
        execute = parse_source_program((SOURCE / "execute.trama").read_text(encoding="utf-8"))
        event = parse_source_program((SOURCE / "event_pipeline.trama").read_text(encoding="utf-8"))

        self.assertEqual(typecheck_source_program(execute, entry="execute").status, "passed")
        self.assertEqual(typecheck_source_program(event, entry="pipeline").status, "passed")

    def test_typechecker_rejects_bad_filter_predicate(self) -> None:
        program = parse_source_program((SOURCE / "bad_type_error.trama").read_text(encoding="utf-8"))

        with self.assertRaisesRegex(TypeCheckError, "filter predicate"):
            typecheck_source_program(program, entry="bad")

    def test_typechecker_rejects_bad_stream_merge(self) -> None:
        program = parse_source_program((SOURCE / "bad_stream_error.trama").read_text(encoding="utf-8"))

        with self.assertRaisesRegex(TypeCheckError, "merge stream type mismatch"):
            typecheck_source_program(program, entry="bad")

    def test_typechecker_rejects_bad_buffer_depth(self) -> None:
        program = parse_source_program((SOURCE / "bad_buffer_error.trama").read_text(encoding="utf-8"))

        with self.assertRaisesRegex(TypeCheckError, "buffer depth"):
            typecheck_source_program(program, entry="bad")

    def test_typechecker_checks_signed_widths_and_types_inside_tuples(self) -> None:
        for payload, code, message in (
            ("SInt<0>", "E_TYPE", "positive integer width"),
            ("(UInt<8>, Misspelled)", "E_UNKNOWN_TYPE", "unknown type Misspelled"),
        ):
            with self.subTest(payload=payload):
                program = parse_source_program(f"fn identity(x: Stream<{payload}>) -> Stream<{payload}> {{ x }}")
                with self.assertRaisesRegex(TypeCheckError, message) as exc:
                    typecheck_source_program(program, entry="identity")
                self.assertEqual(exc.exception.code, code)

    def test_source_compiler_accepts_the_mixed_testcpu_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "mixed"
            code = main([
                "compile", str(ROOT / "examples" / "testcpu_load_store.trama"),
                "--entry", "testcpu", "--simulate", str(ROOT / "examples" / "testcpu_mixed.inputs.json"),
                "--out", str(out_dir),
            ])
            self.assertEqual(code, 0)
            source_report = json.loads((out_dir / "source_report.json").read_text(encoding="utf-8"))
            simulation = json.loads((out_dir / "simulation.json").read_text(encoding="utf-8"))
            self.assertEqual(source_report["typecheck_status"], "passed")
            self.assertTrue(simulation["reference_match"])

    def test_lowering_source_execute_has_join_map_buffer(self) -> None:
        program = parse_source_program((SOURCE / "execute.trama").read_text(encoding="utf-8"))
        typecheck_source_program(program, entry="execute")
        graph = lower_program(program.legacy_program, entry="execute")
        kinds = [node.kind for node in graph.nodes]

        self.assertIn("Join3", kinds)
        self.assertIn("Map", kinds)
        self.assertIn("Buffer", kinds)

    def test_cli_compile_source_emits_reports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "execute_source"
            code = main(
                [
                    "compile",
                    str(SOURCE / "execute.trama"),
                    "--entry",
                    "execute",
                    "--formal",
                    "--out",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            self.assertTrue((out_dir / "source_report.json").exists())
            self.assertTrue((out_dir / "contracts.json").exists())
            self.assertTrue((out_dir / "token_accounting.json").exists())
            self.assertTrue((out_dir / "formal" / "join3_safety.sv").exists())
            source_report = json.loads((out_dir / "source_report.json").read_text(encoding="utf-8"))
            self.assertEqual(source_report["source_language"], "trama")
            self.assertEqual(source_report["typecheck_status"], "passed")
            self.assertEqual(source_report["lowering_status"], "passed")
            report_text = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertIn("Source Compiler:", report_text)


if __name__ == "__main__":
    unittest.main()
