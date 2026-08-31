from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.cli import main


ROOT = Path(__file__).resolve().parents[1]


class SynchronousBaselineTests(unittest.TestCase):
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
