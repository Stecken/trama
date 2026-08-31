from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.cli import main


ROOT = Path(__file__).resolve().parents[1]


class TestCPURequestRTLTests(unittest.TestCase):
    def test_cli_emits_real_request_core_testbench(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "testcpu"
            code = main([str(ROOT / "examples" / "testcpu.trama"), "--simulate", str(ROOT / "examples" / "testcpu.inputs.json"), "-o", str(out)])
            self.assertEqual(code, 0)
            tb = (out / "testcpu_request_tb.sv").read_text(encoding="utf-8")
            self.assertIn("59'h", tb)
            self.assertIn("TESTCPU_REQUEST_RTL_PASS", tb)
            self.assertIn("instructions=%0d registers=%0d memory=%0d", tb)
            self.assertIn("testcpu_request_core_inst.state.regs", tb)

    def test_load_store_testbench_checks_memory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "testcpu"
            code = main([str(ROOT / "examples" / "testcpu_load_store.trama"), "--simulate", str(ROOT / "examples" / "testcpu_load_store.inputs.json"), "-o", str(out)])
            self.assertEqual(code, 0)
            tb = (out / "testcpu_request_tb.sv").read_text(encoding="utf-8")
            self.assertIn('"mem[104]"', tb)
