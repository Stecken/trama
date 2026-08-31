from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ResetRecoveryRTLTests(unittest.TestCase):
    def test_testbench_exercises_reset_before_and_between_transactions(self) -> None:
        tb = (ROOT / "tests" / "rtl" / "testcpu_reset_recovery_tb.sv").read_text(encoding="utf-8")
        self.assertGreaterEqual(tb.count("reset_n=0"), 2)
        self.assertIn("post-reset recovery", tb)
        self.assertIn("TESTCPU_RESET_RECOVERY_PASS", tb)
        self.assertIn("metastability", (ROOT / "scripts" / "collect_reset_recovery.py").read_text(encoding="utf-8"))
