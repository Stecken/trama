from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.cli import main


ROOT = Path(__file__).resolve().parents[1]


class SynchronousBaselineTests(unittest.TestCase):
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
