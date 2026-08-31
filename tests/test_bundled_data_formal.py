from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class BundledDataFormalTests(unittest.TestCase):
    def test_harness_states_source_stability_assumption_and_component_guarantees(self) -> None:
        harness = (ROOT / "formal" / "bundled_data_formal.sv").read_text(encoding="utf-8")
        self.assertIn("assume(in_data == $past(in_data))", harness)
        self.assertIn("assert(buffer_data == in_data)", harness)
        self.assertIn("assert(map_data == in_data)", harness)
        self.assertIn("assert(fork_data0 == in_data", harness)
        self.assertIn("mode prove", (ROOT / "formal" / "bundled_data.sby").read_text(encoding="utf-8"))
