from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.formal import (
    collect_formal_properties,
    discover_formal_tools,
    formal_toolchain_compatibility,
    formal_coverage_with_pipeline_metrics,
)
from trama.lower import lower_program
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


class PipelineInvariantTests(unittest.TestCase):
    def test_pipeline_formal_coverage_metrics_are_computed(self) -> None:
        coverage = formal_coverage_with_pipeline_metrics(
            {
                "total_obligations": 4,
                "checked_obligations": 3,
                "report_only_obligations": 1,
                "placeholder_obligations": 0,
                "unsupported_obligations": 0,
                "failed_obligations": 0,
                "required_obligations": 3,
                "optional_obligations": 1,
                "checked_ratio": 0.75,
                "required_checked_ratio": 1.0,
                "incomplete_reason_summary": ["1 report-only obligation(s) are deferred"],
            },
            [{"status": "passed", "harness": "pipeline_invariants"}],
        )

        self.assertEqual(coverage["pipeline_harnesses_total"], 1)
        self.assertEqual(coverage["pipeline_harnesses_checked"], 1)
        self.assertEqual(coverage["pipeline_harnesses_passed"], 1)
        self.assertEqual(coverage["pipeline_checked_ratio"], 1.0)

    def test_pipeline_obligations_are_checked_not_placeholder(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "testcpu.trama").read_text(encoding="utf-8")),
            entry="testcpu",
        )
        categories = collect_formal_properties(graph)
        checked = {item["obligation_id"] for item in categories["checked"]}
        placeholder = {item["obligation_id"] for item in categories["placeholder"]}

        for obligation in {
            "DECODE_PRODUCES_ONE_DECODED_INSTR",
            "READ_OPERANDS_CONSUMES_DECODED_INSTR",
            "EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT",
            "PIPELINE_PRESERVES_INSTRUCTION_ORDER",
            "TESTCPU_DECODE_ONE",
            "TESTCPU_EXECUTE_ALU_MATCHES_ISA",
            "TESTCPU_RESULT_SPECULATIVE_BEFORE_COMMIT",
        }:
            self.assertIn(obligation, checked)
            self.assertNotIn(obligation, placeholder)

    def test_pipeline_harness_artifact_is_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_formal"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "testcpu.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            formal_dir = out_dir / "formal"
            self.assertTrue((formal_dir / "pipeline_invariants_safety.sv").exists())
            self.assertTrue((formal_dir / "pipeline_invariants_safety.sby").exists())

            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            generated = [Path(path).name for path in data["generated_property_files"]]
            self.assertIn("pipeline_invariants_safety.sv", generated)
            self.assertEqual(data["formal_coverage"]["pipeline_harnesses_total"], 1)
            self.assertEqual(data["formal_coverage"]["pipeline_checked_ratio"], 0.0)
            self.assertEqual(data["pipeline_harnesses"][0]["status"], "skipped_tool_missing")

    def test_pipeline_harness_contains_expected_bounded_program_covers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_formal"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "testcpu.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            sv = (out_dir / "formal" / "pipeline_invariants_safety.sv").read_text(encoding="utf-8")

        self.assertIn("cover(decode_fire);", sv)
        self.assertIn("cover(expected_commit_seq == 2'd2);", sv)
        self.assertIn("dependency_pair", sv)
        self.assertIn("exec_value == expected_alu", sv)

    def test_report_includes_pipeline_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_formal"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "testcpu.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            report = (out_dir / "report.txt").read_text(encoding="utf-8")

        self.assertIn("pipeline checked ratio:", report)
        self.assertIn("pipeline invariant harnesses:", report)
        self.assertIn("pipeline_invariants: skipped_tool_missing", report)

    def test_mocked_pipeline_harness_pass_updates_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_formal"

            def fake_run(command, cwd, eda_backend, timeout):
                return {
                    "command": command,
                    "returncode": 0,
                    "stdout": "DONE (PASS, rc=0)\n",
                    "stderr": "",
                    "backend": eda_backend or "native",
                    "duration_seconds": 0.0,
                    "timed_out": False,
                }

            with patch(
                "trama.formal.discover_formal_tools",
                return_value={
                    "sby": "/usr/bin/sby",
                    "yosys": "/usr/bin/yosys",
                    "boolector": "/usr/bin/boolector",
                },
            ), patch("trama.formal._run_command", side_effect=fake_run):
                code = main(
                    [
                        str(ROOT / "examples" / "testcpu.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["formal_coverage"]["pipeline_checked_ratio"], 1.0)
            self.assertEqual(data["formal_coverage"]["pipeline_harnesses_passed"], 1)
            self.assertEqual(data["pipeline_harnesses"][0]["status"], "passed")

    def test_mocked_pipeline_harness_failure_is_failed_not_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_formal"

            def fake_run(command, cwd, eda_backend, timeout):
                is_pipeline = command[-1] == "pipeline_invariants_safety.sby"
                return {
                    "command": command,
                    "returncode": 1 if is_pipeline else 0,
                    "stdout": "BMC failed!\n" if is_pipeline else "DONE (PASS, rc=0)\n",
                    "stderr": "",
                    "backend": eda_backend or "native",
                    "duration_seconds": 0.0,
                    "timed_out": False,
                }

            with patch(
                "trama.formal.discover_formal_tools",
                return_value={
                    "sby": "/usr/bin/sby",
                    "yosys": "/usr/bin/yosys",
                    "boolector": "/usr/bin/boolector",
                },
            ), patch("trama.formal._run_command", side_effect=fake_run):
                code = main(
                    [
                        str(ROOT / "examples" / "testcpu.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "failed")
            self.assertIn("pipeline_invariants_safety", data["failed_properties"])
            self.assertEqual(data["formal_coverage"]["pipeline_harnesses_failed"], 1)
            self.assertEqual(
                data["failed_assertions"][0]["classification"],
                "pipeline_invariant_harness",
            )

    def test_real_pipeline_harness_runs_when_available(self) -> None:
        oss_bin = Path("/tmp/oss-cad-suite/bin")
        path_prefix = str(oss_bin) if (oss_bin / "sby").exists() else ""
        env_path = os.environ.get("PATH", "")
        patched_path = f"{path_prefix}:{env_path}" if path_prefix else env_path
        with patch.dict(os.environ, {"PATH": patched_path}):
            tools = discover_formal_tools()
        if "sby" not in tools:
            self.skipTest("no formal tool available")
        compatibility = formal_toolchain_compatibility(tools)
        if compatibility and compatibility["status"] == "incompatible":
            self.skipTest("installed formal toolchain is incompatible")

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_formal"
            with patch.dict(os.environ, {"PATH": patched_path}):
                code = main(
                    [
                        str(ROOT / "examples" / "testcpu.trama"),
                        "--formal",
                        "--formal-depth",
                        "2",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["pipeline_harnesses"][0]["status"], "passed")
            self.assertEqual(
                [
                    item
                    for item in data["failed_assertions"]
                    if item.get("classification") == "pipeline_invariant_harness"
                ],
                [],
            )

    def test_pipeline_invariants_doc_mentions_limitations(self) -> None:
        text = (ROOT / "docs" / "PIPELINE_INVARIANTS.md").read_text(encoding="utf-8")

        self.assertIn("bounded formal harness", text)
        self.assertIn("one-instruction", text)
        self.assertIn("dependency-pair", text)
        self.assertIn("does not prove", text)


if __name__ == "__main__":
    unittest.main()
