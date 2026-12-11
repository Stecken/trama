from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.rtl.parse_yosys_stats import parse_stats
from trama.cli import main
from trama.synchronous_baseline import emit_synchronous_testcpu_rtl, emit_synchronous_testcpu_tb


ROOT = Path(__file__).resolve().parents[1]


class SynchronousBaselineTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "Icarus required")
    def test_full_image_falls_through_to_pc_256_with_zero_initialized_memory(self) -> None:
        fixture = {"instrs": [{"op": "Nop"}] * 254 + [
            {"op": "Load", "rd": 1, "base": 0, "offset": 8},
            {"op": "AddImm", "rd": 2, "rs1": 1, "imm": 17},
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "core.sv").write_text(emit_synchronous_testcpu_rtl(fixture), encoding="utf-8")
            (path / "tb.sv").write_text(emit_synchronous_testcpu_tb(fixture), encoding="utf-8")
            subprocess.run(["iverilog", "-g2012", "-o", "run.vvp", "core.sv", "tb.sv"], cwd=path, check=True)
            run = subprocess.run(["vvp", "run.vvp"], cwd=path, check=True, capture_output=True, text=True, timeout=30)
            self.assertIn("SYNC_BASELINE_PASS", run.stdout)

    def test_synthesis_stats_support_current_and_legacy_yosys_formats(self) -> None:
        for stats in (
            "  12 wires\n  32 wire bits\n  3 cells\n  3 $_DFFE_PP_\n",
            "  Number of wires: 12\n  Number of wire bits: 32\n  Number of cells: 3\n  $_DFFE_PP_ 3\n",
        ):
            report = parse_stats(stats)
            self.assertEqual(report["status"], "parsed")
            self.assertEqual((report["wires"], report["wire_bits"], report["cells"]), (12, 32, 3))
            self.assertEqual(report["cell_types"], {"$_DFFE_PP_": 3})
        self.assertEqual(parse_stats("")["status"], "incomplete")

    def _compile_baseline(self, fixture: str) -> tuple[Path, tempfile.TemporaryDirectory[str]]:
        tmp = tempfile.TemporaryDirectory()
        out_dir = Path(tmp.name) / "baseline"
        source_name = fixture.replace(".inputs.json", ".trama")
        code = main([
            str(ROOT / "examples" / source_name),
            "--simulate", str(ROOT / "examples" / fixture),
            "--sync-baseline", "-o", str(out_dir),
        ])
        self.assertEqual(code, 0)
        return out_dir, tmp

    def test_testcpu_baseline_matches_async_final_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "baseline"
            code = main([
                str(ROOT / "examples" / "testcpu.trama"),
                "--simulate", str(ROOT / "examples" / "testcpu.inputs.json"),
                "--sync-baseline", "-o", str(out_dir),
            ])
            self.assertEqual(code, 0)
            result = json.loads((out_dir / "sync_baseline.json").read_text(encoding="utf-8"))
            self.assertEqual(result["kind"], "synchronous_single_issue_reference")
            self.assertEqual(result["cycles"], 8)
            self.assertTrue(result["async_state_match"])
            self.assertIn("module trama_sync_testcpu", (out_dir / "sync_baseline.sv").read_text(encoding="utf-8"))
            self.assertIn("instr_target", (out_dir / "sync_baseline.sv").read_text(encoding="utf-8"))
            self.assertIn("SYNC_BASELINE_PASS", (out_dir / "sync_baseline_tb.sv").read_text(encoding="utf-8"))
            self.assertIn("sync_baseline_stats.txt", (out_dir / "sync_baseline_synth.ys").read_text(encoding="utf-8"))
            self.assertIn("module trama_sync_fpga", (out_dir / "sync_baseline_fpga.sv").read_text(encoding="utf-8"))

    def test_baseline_emits_memory_program_and_checks_memory(self) -> None:
        out_dir, tmp = self._compile_baseline("testcpu_load_store.inputs.json")
        try:
            testbench = (out_dir / "sync_baseline_tb.sv").read_text(encoding="utf-8")
            rtl = (out_dir / "sync_baseline.sv").read_text(encoding="utf-8")
            self.assertIn("8'd1: begin instr_op=4'd8", rtl)
            self.assertIn("8'd3: begin instr_op=4'd9", rtl)
            self.assertIn('"mem[104]"', testbench)
        finally:
            tmp.cleanup()

    def test_baseline_emits_control_flow_for_execution_inside_rtl(self) -> None:
        out_dir, tmp = self._compile_baseline("testcpu_branch.inputs.json")
        try:
            rtl = (out_dir / "sync_baseline.sv").read_text(encoding="utf-8")
            testbench = (out_dir / "sync_baseline_tb.sv").read_text(encoding="utf-8")
            self.assertIn("4'd11: if", rtl)
            self.assertIn("instr_target=8'd5", rtl)
            self.assertNotIn("executed_instructions", testbench)
        finally:
            tmp.cleanup()
