from __future__ import annotations

import unittest
from pathlib import Path

from trama.components import emit_component_library


ROOT = Path(__file__).resolve().parents[1]


class TestCPUMemoryFormalTests(unittest.TestCase):
    def test_architectural_state_uses_memory_component(self) -> None:
        bundle = emit_component_library()
        self.assertIn("module testcpu_memory(", bundle)
        self.assertIn("testcpu_memory memory(", bundle)

    def test_memory_harness_checks_write_and_stability_for_symbolic_word(self) -> None:
        harness = (ROOT / "formal" / "testcpu_memory_formal.sv").read_text(encoding="utf-8")
        self.assertIn("$past(write_enable)", harness)
        self.assertIn("probe_data == $past(write_data)", harness)
        self.assertIn("probe_data == $past(probe_data)", harness)
        self.assertIn("read_data == probe_data", harness)
