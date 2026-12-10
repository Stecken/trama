from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from trama.cli import main
from trama.components import emit_component_library
from trama.hdl_sim import discover_hdl_simulator
from trama.testcpu_rtl import emit_testcpu_program_testbench
from trama.toolchain import run_eda_command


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

    def test_full_program_can_jump_to_zero_from_word_255_then_halt_at_256(self) -> None:
        simulator = discover_hdl_simulator()
        if simulator is None:
            self.skipTest("no HDL simulator available")
        program = [{"op": "Nop"} for _ in range(256)]
        program[0] = {"op": "AddImm", "rd": 2, "rs1": 2, "imm": 1}
        program[1] = {"op": "Bne", "rs1": 2, "rs2": 3, "target": 255}
        program[2] = {"op": "MovImm", "rd": 1, "imm": 1}
        program[3] = {"op": "Jump", "target": 255}
        program[255] = {"op": "Beq", "rs1": 1, "rs2": 0, "target": 0}
        fixture = {"instrs": program, "services": {"regs0": {"registers": {"3": 2}}}}
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "components.sv").write_text(emit_component_library(), encoding="utf-8")
            (work / "tb.sv").write_text(emit_testcpu_program_testbench(fixture), encoding="utf-8")
            compile_result = run_eda_command(
                simulator.compile_command + ["-g2012", "-s", "tb_testcpu_program_core", "-o", "tb.vvp", "components.sv", "tb.sv"],
                work, backend=simulator.backend, timeout=20,
            )
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            result = run_eda_command(simulator.run_command + ["tb.vvp"], work, backend=simulator.backend, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("TESTCPU_PROGRAM_RTL_PASS instructions=8 final_pc=256 flushes=3", result.stdout)
