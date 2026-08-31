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
    formal_coverage_with_commit_metrics,
)
from trama.lower import lower_program
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


class CommitDisciplineFormalizationTests(unittest.TestCase):
    def test_commit_formal_coverage_metrics_are_computed(self) -> None:
        coverage = formal_coverage_with_commit_metrics(
            {
                "total_obligations": 3,
                "checked_obligations": 2,
                "report_only_obligations": 1,
                "placeholder_obligations": 0,
                "unsupported_obligations": 0,
                "failed_obligations": 0,
                "required_obligations": 2,
                "optional_obligations": 1,
                "checked_ratio": 2 / 3,
                "required_checked_ratio": 1.0,
                "incomplete_reason_summary": ["1 report-only obligation(s) are deferred"],
            },
            [{"status": "passed", "harness": "commit_discipline"}],
        )

        self.assertEqual(coverage["commit_harnesses_total"], 1)
        self.assertEqual(coverage["commit_harnesses_checked"], 1)
        self.assertEqual(coverage["commit_harnesses_passed"], 1)
        self.assertEqual(coverage["commit_checked_ratio"], 1.0)

    def test_commit_obligations_are_checked_not_placeholder(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "commit_writeback.trama").read_text(encoding="utf-8")),
            entry="writeback",
        )
        categories = collect_formal_properties(graph)
        checked = {item["obligation_id"] for item in categories["checked"]}
        placeholder = {item["obligation_id"] for item in categories["placeholder"]}

        for obligation in {
            "COMMIT_CONSUMES_SPECULATIVE",
            "COMMIT_PRODUCES_COMMITTED",
            "COMMIT_PRESERVES_ORDER",
        }:
            self.assertIn(obligation, checked)
            self.assertNotIn(obligation, placeholder)

    def test_commit_harness_artifact_is_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "commit_formal"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "commit_writeback.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            formal_dir = out_dir / "formal"
            self.assertTrue((formal_dir / "commit_discipline_safety.sv").exists())
            self.assertTrue((formal_dir / "commit_discipline_safety.sby").exists())
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            generated = [Path(path).name for path in data["generated_property_files"]]
            self.assertIn("commit_discipline_safety.sv", generated)
            self.assertEqual(data["formal_coverage"]["commit_harnesses_total"], 1)
            self.assertEqual(data["formal_coverage"]["commit_checked_ratio"], 0.0)
            self.assertEqual(data["commit_harnesses"][0]["status"], "skipped_tool_missing")

    def test_report_includes_commit_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "commit_formal"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "commit_writeback.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            report = (out_dir / "report.txt").read_text(encoding="utf-8")

        self.assertIn("commit checked ratio:", report)
        self.assertIn("commit-discipline harnesses:", report)
        self.assertIn("commit_discipline: skipped_tool_missing", report)

    def test_mocked_commit_harness_pass_updates_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "commit_formal"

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
                        str(ROOT / "examples" / "commit_writeback.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["formal_coverage"]["commit_checked_ratio"], 1.0)
            self.assertEqual(data["formal_coverage"]["commit_harnesses_passed"], 1)
            self.assertEqual(data["commit_harnesses"][0]["status"], "passed")

    def test_mocked_commit_harness_failure_is_failed_not_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "commit_formal"

            def fake_run(command, cwd, eda_backend, timeout):
                is_commit = command[-1] == "commit_discipline_safety.sby"
                return {
                    "command": command,
                    "returncode": 1 if is_commit else 0,
                    "stdout": "BMC failed!\n" if is_commit else "DONE (PASS, rc=0)\n",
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
                        str(ROOT / "examples" / "commit_writeback.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "failed")
            self.assertIn("commit_discipline_safety", data["failed_properties"])
            self.assertEqual(data["formal_coverage"]["commit_harnesses_failed"], 1)
            self.assertEqual(
                data["failed_assertions"][0]["classification"],
                "commit_discipline_harness",
            )

    def test_real_commit_harness_runs_when_available(self) -> None:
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
            out_dir = Path(tmp) / "commit_formal"
            with patch.dict(os.environ, {"PATH": patched_path}):
                code = main(
                    [
                        str(ROOT / "examples" / "commit_writeback.trama"),
                        "--formal",
                        "--formal-depth",
                        "2",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["commit_harnesses"][0]["status"], "passed")
            self.assertEqual(
                [
                    item
                    for item in data["failed_assertions"]
                    if item.get("classification") == "commit_discipline_harness"
                ],
                [],
            )

    def test_commit_formalization_doc_mentions_limitations(self) -> None:
        text = (ROOT / "docs" / "COMMIT_DISCIPLINE_FORMALIZATION.md").read_text(encoding="utf-8")

        self.assertIn("bounded formal harness", text)
        self.assertIn("COMMIT_CONSUMES_SPECULATIVE", text)
        self.assertIn("not a full proof", text)


if __name__ == "__main__":
    unittest.main()
