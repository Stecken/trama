from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.formal import discover_formal_tools, formal_coverage_with_service_metrics


ROOT = Path(__file__).resolve().parents[1]


class StateServiceFormalizationTests(unittest.TestCase):
    def test_service_formal_coverage_metrics_are_computed(self) -> None:
        coverage = formal_coverage_with_service_metrics(
            {
                "total_obligations": 2,
                "checked_obligations": 1,
                "report_only_obligations": 1,
                "placeholder_obligations": 0,
                "unsupported_obligations": 0,
                "failed_obligations": 0,
                "required_obligations": 1,
                "optional_obligations": 1,
                "checked_ratio": 0.5,
                "required_checked_ratio": 1.0,
                "incomplete_reason_summary": ["1 report-only obligation(s) are deferred"],
            },
            [
                {"status": "passed", "service_type": "RegFile"},
                {"status": "skipped_tool_missing", "service_type": "MemoryService"},
            ],
        )

        self.assertEqual(coverage["service_harnesses_total"], 2)
        self.assertEqual(coverage["service_harnesses_checked"], 1)
        self.assertEqual(coverage["service_harnesses_passed"], 1)
        self.assertEqual(coverage["service_harnesses_skipped"], 1)
        self.assertEqual(coverage["service_checked_ratio"], 0.5)
        self.assertEqual(coverage["architectural_state_checked_ratio"], 0.5)

    def test_regfile_and_memory_service_harness_artifacts_are_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv_formal"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "tiny_riscv.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            formal_dir = out_dir / "formal"
            self.assertTrue((formal_dir / "regfile_service_safety.sv").exists())
            self.assertTrue((formal_dir / "regfile_service_safety.sby").exists())
            self.assertTrue((formal_dir / "memory_service_safety.sv").exists())
            self.assertTrue((formal_dir / "memory_service_safety.sby").exists())

            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            generated = [Path(path).name for path in data["generated_property_files"]]
            self.assertIn("regfile_service_safety.sv", generated)
            self.assertIn("memory_service_safety.sv", generated)
            self.assertEqual(data["formal_coverage"]["service_harnesses_total"], 2)
            self.assertEqual(data["formal_coverage"]["service_checked_ratio"], 0.0)
            self.assertEqual(
                {item["status"] for item in data["service_harnesses"]},
                {"skipped_tool_missing"},
            )

    def test_report_includes_state_service_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv_formal"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "tiny_riscv.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            report = (out_dir / "report.txt").read_text(encoding="utf-8")

        self.assertIn("service checked ratio:", report)
        self.assertIn("architectural state checked ratio:", report)
        self.assertIn("state-service harnesses:", report)
        self.assertIn("RegFile: skipped_tool_missing", report)
        self.assertIn("MemoryService: skipped_tool_missing", report)

    def test_mocked_service_harness_pass_updates_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv_formal"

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
                        str(ROOT / "examples" / "tiny_riscv.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["formal_coverage"]["service_checked_ratio"], 1.0)
            self.assertEqual(data["formal_coverage"]["architectural_state_checked_ratio"], 1.0)
            self.assertEqual(data["formal_coverage"]["service_harnesses_passed"], 2)
            self.assertEqual(
                {item["status"] for item in data["service_harnesses"]},
                {"passed"},
            )
            self.assertEqual(data["status"], "incomplete")

    def test_mocked_service_harness_failure_is_failed_not_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv_formal"

            def fake_run(command, cwd, eda_backend, timeout):
                is_memory = command[-1] == "memory_service_safety.sby"
                return {
                    "command": command,
                    "returncode": 1 if is_memory else 0,
                    "stdout": "BMC failed!\n" if is_memory else "DONE (PASS, rc=0)\n",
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
                        str(ROOT / "examples" / "tiny_riscv.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "failed")
            self.assertIn("memory_service_safety", data["failed_properties"])
            self.assertEqual(data["formal_coverage"]["service_harnesses_failed"], 1)
            self.assertEqual(
                data["failed_assertions"][0]["classification"],
                "state_service_harness",
            )

    def test_real_state_service_formal_harnesses_run_when_available(self) -> None:
        oss_bin = Path("/tmp/oss-cad-suite/bin")
        path_prefix = str(oss_bin)
        if not (oss_bin / "sby").exists():
            path_prefix = ""
        env_path = os.environ.get("PATH", "")
        patched_path = f"{path_prefix}:{env_path}" if path_prefix else env_path
        with patch.dict(os.environ, {"PATH": patched_path}):
            tools = discover_formal_tools()
        if "sby" not in tools:
            self.skipTest("no formal tool available")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "tiny_riscv_formal"
            with patch.dict(os.environ, {"PATH": patched_path}):
                code = main(
                    [
                        str(ROOT / "examples" / "tiny_riscv.trama"),
                        "--formal",
                        "--formal-depth",
                        "2",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            service_files = {
                Path(item["sby_file"]).name: item["status"]
                for item in data["service_harnesses"]
            }
            self.assertIn("regfile_service_safety.sby", service_files)
            self.assertIn("memory_service_safety.sby", service_files)
            self.assertNotIn("failed", service_files.values())
            self.assertEqual(
                [
                    item
                    for item in data["failed_assertions"]
                    if item.get("classification") == "state_service_harness"
                ],
                [],
            )

    def test_state_service_formalization_doc_mentions_limitations(self) -> None:
        text = (ROOT / "docs" / "STATE_SERVICE_FORMALIZATION.md").read_text(encoding="utf-8")

        self.assertIn("bounded formal harnesses", text)
        self.assertIn("RegFile", text)
        self.assertIn("MemoryService", text)
        self.assertIn("does not prove", text)


if __name__ == "__main__":
    unittest.main()
