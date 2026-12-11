from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.lower import lower_program
from trama.parser import parse_program
from trama.rtl_refinement import collect_tnet_rtl_refinement
from trama.simulator import simulate_tnet


ROOT = Path(__file__).resolve().parents[1]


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
            self.assertEqual(result["program_core_refinement"]["status"], "incomplete")

    def test_program_core_refinement_requires_induction_and_a_reachable_trace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            induction_marker = root / "testcpu_program_formal" / "PASS"
            cover_marker = root / "testcpu_program_cover" / "PASS"
            trace = cover_marker.parent / "engine_0" / "trace0.vcd"
            induction_marker.parent.mkdir()
            induction_marker.touch()
            trace.parent.mkdir(parents=True)
            cover_marker.touch()
            trace.touch()

            result = collect_tnet_rtl_refinement(root / "testcpu", root / "testcpu_alu_formal")
            self.assertEqual(result["program_core_refinement"]["status"], "incomplete")

            trace.write_text("$enddefinitions $end\n", encoding="utf-8")
            result = collect_tnet_rtl_refinement(root / "testcpu", root / "testcpu_alu_formal")
            self.assertEqual(result["program_core_refinement"]["status"], "passed")
            self.assertEqual(result["program_core_refinement"]["mixed_sequence_vcd"], str(trace))
            self.assertEqual(result["program_core_refinement"]["issue_wrappers"]["sync"]["status"], "incomplete")
            sync_proof = root / "testcpu_program_sync_prove"
            sync_proof.mkdir()
            (sync_proof / "PASS").touch()
            sync_cover = root / "testcpu_program_sync_cover"
            (sync_cover / "engine_0").mkdir(parents=True)
            (sync_cover / "PASS").touch()
            for i in range(3):
                (sync_cover / "engine_0" / f"trace{i}.vcd").write_text("$enddefinitions $end\n")
            result = collect_tnet_rtl_refinement(root / "testcpu", root / "testcpu_alu_formal")
            self.assertEqual(result["program_core_refinement"]["issue_wrappers"]["sync"]["status"], "passed")
            self.assertEqual(result["program_core_refinement"]["issue_wrappers"]["gated"]["status"], "incomplete")

    def test_missing_formal_evidence_is_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = collect_tnet_rtl_refinement(root, root / "formal")
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["pipeline_rtl_refinement"]["status"], "incomplete")

    def test_retirement_comparison_detects_an_intermediate_write_difference(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "testcpu_flush.trama").read_text(encoding="utf-8")),
            entry="testcpu",
        )
        simulation = simulate_tnet(graph, {"instrs": [
            {"op": "Jump", "target": 2},
            {"op": "MovImm", "rd": 1, "imm": 99},
            {"op": "MovImm", "rd": 1, "imm": 7},
            {"op": "MovImm", "rd": 1, "imm": 8},
        ]})
        rtl = {
            "status": "passed",
            "checks": {"final_pc": 4},
            "retirement_trace": [
                {"pc": 0, "opcode": 10, "next_pc": 2, "redirects": 1, "register_write": None, "memory_write": None},
                {"pc": 2, "opcode": 1, "next_pc": 3, "redirects": 1, "register_write": {"rd": 1, "value": 7}, "memory_write": None},
                {"pc": 3, "opcode": 1, "next_pc": 4, "redirects": 1, "register_write": {"rd": 1, "value": 8}, "memory_write": None},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = root / "testcpu_flush"
            fixture.mkdir()
            (fixture / "simulation.json").write_text(simulation.to_json(), encoding="utf-8")
            rtl_result = fixture / "testcpu_program_result.json"
            rtl_result.write_text(json.dumps(rtl), encoding="utf-8")
            result = collect_tnet_rtl_refinement(root / "testcpu", root / "formal")
            self.assertEqual(result["pipeline_rtl_refinement"]["cases"]["flush"]["status"], "passed")

            rtl["retirement_trace"][1]["register_write"]["value"] = 6
            rtl_result.write_text(json.dumps(rtl), encoding="utf-8")
            result = collect_tnet_rtl_refinement(root / "testcpu", root / "formal")
            comparison = result["pipeline_rtl_refinement"]["cases"]["flush"]
            self.assertEqual(comparison["status"], "failed")
            self.assertEqual(comparison["first_retirement_difference"]["instruction"], 2)
