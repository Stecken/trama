from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.rtl_refinement import collect_tnet_rtl_refinement


class RTLRefinementTests(unittest.TestCase):
    def test_requires_tnet_rtl_and_formal_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tnet = root / "testcpu"
            formal = root / "formal"
            tnet.mkdir()
            formal.mkdir()
            (tnet / "simulation.json").write_text(json.dumps({"reference_match": True}), encoding="utf-8")
            (tnet / "testcpu_request_result.json").write_text(
                json.dumps({"status": "passed", "checks": {"instructions": 8, "registers": 32, "memory": 0}}),
                encoding="utf-8",
            )
            (formal / "PASS").touch()
            (root / "testcpu_step_formal").mkdir()
            (root / "testcpu_step_formal" / "PASS").touch()
            (root / "testcpu_arch_state_formal").mkdir()
            (root / "testcpu_arch_state_formal" / "PASS").touch()
            (root / "testcpu_memory_formal").mkdir()
            (root / "testcpu_memory_formal" / "PASS").touch()
            (root / "testcpu_control_formal").mkdir()
            (root / "testcpu_control_formal" / "PASS").touch()
            for fixture in ("testcpu_branch", "testcpu_flush"):
                fixture_dir = root / fixture
                fixture_dir.mkdir()
                (fixture_dir / "testcpu_program_result.json").write_text(
                    json.dumps({"status": "passed"}), encoding="utf-8"
                )
            result = collect_tnet_rtl_refinement(tnet, formal)
            self.assertEqual(result["status"], "passed_bounded_compositional")
            self.assertTrue(all(result["obligations"].values()))

    def test_missing_formal_evidence_is_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = collect_tnet_rtl_refinement(root, root / "formal")
            self.assertEqual(result["status"], "incomplete")
