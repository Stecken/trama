from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from trama.cli import main
from trama.components import emit_component_library


ROOT = Path(__file__).resolve().parents[1]


class TestCPUControlRTLTests(unittest.TestCase):
    def test_program_core_uses_control_and_architectural_state(self) -> None:
        bundle = emit_component_library()
        self.assertIn("module testcpu_control(", bundle)
        self.assertIn("module testcpu_program_core(", bundle)
        self.assertIn("testcpu_control control(", bundle)
        self.assertIn("testcpu_arch_state state(", bundle)
        self.assertIn("program_write_enable", bundle)

    def test_cli_emits_program_driven_control_flow_testbench(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "branch"
            code = main([
                str(ROOT / "examples" / "testcpu_branch.trama"),
                "--simulate",
                str(ROOT / "examples" / "testcpu_branch.inputs.json"),
                "-o",
                str(out),
            ])
            self.assertEqual(code, 0)
            tb = (out / "testcpu_program_tb.sv").read_text(encoding="utf-8")
            self.assertIn("testcpu_program_core dut", tb)
            self.assertIn("TESTCPU_PROGRAM_RTL_PASS", tb)
            self.assertIn("pc expected=11", tb)

    def test_control_formal_harness_covers_jump_branches_and_flush(self) -> None:
        harness = (ROOT / "formal" / "testcpu_control_formal.sv").read_text(encoding="utf-8")
        self.assertIn("op == 10", harness)
        self.assertIn("op == 11", harness)
        self.assertIn("op == 12", harness)
        self.assertIn("assert(flush", harness)
