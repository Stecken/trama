from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.hdl_sim import HDLSimulator
from trama.rtl_simbench import SMOKE_PASS
from trama.lower import lower_program
from trama.parser import parse_program
from trama.synthesis import parse_yosys_output, run_post_synth_equivalence


ROOT = Path(__file__).resolve().parents[1]


class SynthesisValidationTests(unittest.TestCase):
    def test_synth_produces_synthesis_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}), patch(
                "trama.synthesis.discover_synthesis_tools", return_value={}
            ):
                code = main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--asic-flow",
                        "--synth",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            self.assertTrue((out_dir / "asic" / "reports" / "synthesis.json").exists())

    def test_synthesis_json_is_skipped_when_yosys_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}), patch(
                "trama.synthesis.discover_synthesis_tools", return_value={}
            ):
                main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--asic-flow",
                        "--synth",
                        "-o",
                        str(out_dir),
                    ]
                )

            data = json.loads(
                (out_dir / "asic" / "reports" / "synthesis.json").read_text(encoding="utf-8")
            )
            self.assertEqual(data["status"], "skipped")
            self.assertEqual(data["reason"], "no Yosys synthesis tool found")
            self.assertIsNone(data["selected_tool"])
            self.assertIn("commands_run", data)
            self.assertIn("artifacts", data)

    def test_require_synth_fails_cleanly_when_yosys_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}), patch(
                "trama.synthesis.discover_synthesis_tools", return_value={}
            ):
                code = main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--require-synth",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 1)
            data = json.loads(
                (out_dir / "asic" / "reports" / "synthesis.json").read_text(encoding="utf-8")
            )
            self.assertEqual(data["status"], "skipped")

    def test_synthesis_section_appears_in_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}), patch(
                "trama.synthesis.discover_synthesis_tools", return_value={}
            ):
                main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--asic-flow",
                        "--synth",
                        "-o",
                        str(out_dir),
                    ]
                )

            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertIn("Synthesis and Post-Synthesis Validation:", report)
            self.assertIn("synthesis requested: yes", report)
            self.assertIn("synthesis status: skipped", report)
            self.assertIn("synthesized netlist: none", report)

    def test_parse_yosys_output_extracts_warnings_errors_and_stats(self) -> None:
        parsed = parse_yosys_output(
            """
            Warning: wire foo is unused.
            ERROR: unsupported cell type
            Number of wires: 12
            Number of cells: 3
            $and 2
            """
        )

        self.assertEqual(parsed["warnings"], ["Warning: wire foo is unused."])
        self.assertEqual(parsed["errors"], ["ERROR: unsupported cell type"])
        self.assertEqual(parsed["unsupported_constructs"], ["ERROR: unsupported cell type"])
        self.assertEqual(parsed["area_stat_summary"]["wires"], 12)
        self.assertEqual(parsed["area_stat_summary"]["cells"], 3)
        self.assertEqual(parsed["area_stat_summary"]["cell_and"], 2)

    def test_post_synth_equivalence_is_skipped_when_netlist_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}), patch(
                "trama.synthesis.discover_synthesis_tools", return_value={}
            ):
                main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--asic-flow",
                        "--synth",
                        "--post-synth-sim",
                        "-o",
                        str(out_dir),
                    ]
                )

            path = out_dir / "asic" / "reports" / "post_synth_equivalence.json"
            self.assertTrue(path.exists())
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "skipped")
            self.assertEqual(data["reason"], "synthesized netlist unavailable")

    def test_post_synth_sim_is_attempted_without_tnet_reference(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "minipipe.trama").read_text(encoding="utf-8")),
            entry="minipipe",
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            netlist = out_dir / "top_synth.v"
            netlist.write_text("module minipipe_async(); endmodule\n", encoding="utf-8")
            (out_dir / "tb.sv").write_text("module tb_minipipe_async; endmodule\n", encoding="utf-8")
            simulator = HDLSimulator(
                name="iverilog",
                compile_command=["iverilog"],
                run_command=["vvp"],
                version="fake",
            )

            def fake_run(command, cwd, backend):
                stdout = ""
                if command[0] == "vvp":
                    stdout = f"{SMOKE_PASS}\n"
                return {
                    "command": command,
                    "returncode": 0,
                    "stdout": stdout,
                    "stderr": "",
                    "backend": backend or "native",
                    "duration_seconds": 0.0,
                    "timed_out": False,
                }

            with patch("trama.synthesis.discover_hdl_simulator", return_value=simulator), patch(
                "trama.synthesis._run_command",
                side_effect=fake_run,
            ):
                result = run_post_synth_equivalence(
                    graph=graph,
                    simulation=None,
                    out_dir=out_dir,
                    source_file="examples/minipipe.trama",
                    entry="minipipe",
                    netlist_path=netlist,
                )

        self.assertEqual(result["status"], "post_synth_sim_ran")
        self.assertIsNone(result["match"])
        self.assertIn("not compared", result["reason"])
        self.assertEqual(len(result["commands_run"]), 2)

    def test_synthesis_json_schema_contains_expected_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "merge"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}), patch(
                "trama.synthesis.discover_synthesis_tools", return_value={}
            ):
                main(
                    [
                        str(ROOT / "examples" / "merge.trama"),
                        "--asic-flow",
                        "--synth",
                        "-o",
                        str(out_dir),
                    ]
                )

            data = json.loads(
                (out_dir / "asic" / "reports" / "synthesis.json").read_text(encoding="utf-8")
            )
            for key in [
                "status",
                "selected_tool",
                "commands_run",
                "artifacts",
                "generated_netlist_path",
                "warnings",
                "errors",
                "area_stat_summary",
                "limitations",
            ]:
                self.assertIn(key, data)


if __name__ == "__main__":
    unittest.main()
