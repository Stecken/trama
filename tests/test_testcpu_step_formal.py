from __future__ import annotations

import unittest
from pathlib import Path

from trama.components import emit_component_library


ROOT = Path(__file__).resolve().parents[1]


class TestCPUStepFormalTests(unittest.TestCase):
    def test_request_core_uses_proved_step_and_handshake_components(self) -> None:
        bundle = emit_component_library()
        self.assertIn("module testcpu_step(", bundle)
        self.assertIn("module testcpu_request_handshake(", bundle)
        self.assertIn("testcpu_step step(", bundle)
        self.assertIn("testcpu_request_handshake handshake(", bundle)

    def test_harness_covers_register_memory_and_handshake_effects(self) -> None:
        harness = (ROOT / "formal" / "testcpu_step_formal.sv").read_text(encoding="utf-8")
        self.assertIn("reference_result", harness)
        self.assertIn("register_write_enable", harness)
        self.assertIn("memory_write_enable", harness)
        self.assertIn("ack_req == instr_req", harness)
        self.assertIn("instr_ack == ack_ack", harness)
