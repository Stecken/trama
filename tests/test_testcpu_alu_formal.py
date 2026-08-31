from __future__ import annotations

import unittest
from pathlib import Path

from trama.components import emit_component_library


ROOT = Path(__file__).resolve().parents[1]


class TestCPUALUFormalTests(unittest.TestCase):
    def test_component_bundle_uses_separate_alu(self) -> None:
        bundle = emit_component_library()
        self.assertIn("module testcpu_alu(", bundle)
        self.assertIn("testcpu_alu alu(", bundle)

    def test_formal_harness_covers_every_arithmetic_opcode(self) -> None:
        harness = (ROOT / "formal" / "testcpu_alu_formal.sv").read_text(encoding="utf-8")
        for opcode in range(1, 8):
            self.assertIn(f"op == {opcode}", harness)
        self.assertIn("op >= 8", harness)
        self.assertIn("mode prove", (ROOT / "formal" / "testcpu_alu.sby").read_text(encoding="utf-8"))
