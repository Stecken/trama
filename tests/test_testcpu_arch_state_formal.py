from __future__ import annotations

import unittest
from pathlib import Path

from trama.components import emit_component_library


ROOT = Path(__file__).resolve().parents[1]


class TestCPUArchStateFormalTests(unittest.TestCase):
    def test_request_core_uses_architectural_state_component(self) -> None:
        bundle = emit_component_library()
        self.assertIn("module testcpu_arch_state(", bundle)
        self.assertIn("testcpu_arch_state state(", bundle)

    def test_inductive_harness_has_independent_register_state_and_symbolic_probe(self) -> None:
        harness = (ROOT / "formal" / "testcpu_arch_state_formal.sv").read_text(encoding="utf-8")
        self.assertIn("reference_regs", harness)
        self.assertIn("register_probe", harness)
        self.assertIn("assume(op <= 4'd7)", harness)
        self.assertIn("mode prove", (ROOT / "formal" / "testcpu_arch_state.sby").read_text(encoding="utf-8"))
