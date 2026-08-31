from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.formal import (
    collect_formal_properties,
    discover_formal_tools,
    formal_toolchain_compatibility,
    formal_coverage_metrics,
    parse_failed_assertions,
    parse_formal_status,
)
from trama.lower import lower_program
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


class FormalHarnessTests(unittest.TestCase):
    def test_formal_json_is_skipped_when_no_formal_tool_is_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "skipped_tool_missing")
            self.assertEqual(data["reason"], "no SymbiYosys formal tool found")
            self.assertIsNone(data["selected_tool"])
            self.assertTrue((out_dir / "formal" / "trama_formal.sby").exists())
            self.assertTrue((out_dir / "formal" / "properties_formal_top.sv").exists())
            self.assertTrue((out_dir / "formal" / "local_contracts.sv").exists())

    def test_require_formal_fails_cleanly_when_no_formal_tool_is_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--require-formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 1)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "skipped_tool_missing")
            self.assertEqual(data["reason"], "no SymbiYosys formal tool found")

    def test_report_includes_formal_check_harness_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "counter"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "counter.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertIn("Formal Check Harness:", report)
            self.assertIn("run requested: yes", report)
            self.assertIn("status: skipped_tool_missing", report)
            self.assertIn("formal coverage:", report)
            self.assertIn("checked ratio:", report)
            self.assertIn("no SymbiYosys formal tool found", report)

    def test_formal_property_registry_lists_categories(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "event_pipeline.trama").read_text(encoding="utf-8")),
            entry="pipeline",
        )

        categories = collect_formal_properties(graph)

        self.assertIn("assert", categories)
        self.assertIn("assume", categories)
        self.assertIn("cover", categories)
        self.assertIn("report_only", categories)
        self.assertTrue(categories["assert"])
        self.assertTrue(any(item["obligation_id"] == "MAP_PRODUCES_ONE" for item in categories["assert"]))
        self.assertTrue(any(item["obligation_id"] == "MAP_FUNCTION_PURITY" for item in categories["assume"]))

    def test_generated_sby_contains_formal_depth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "fork.trama"),
                        "--formal",
                        "--formal-depth",
                        "7",
                        "-o",
                        str(out_dir),
                    ]
                )

            sby = (out_dir / "formal" / "trama_formal.sby").read_text(encoding="utf-8")
            self.assertIn("depth 7", sby)
            self.assertIn("mode bmc", sby)

    def test_parse_formal_status_detects_mocked_failed_result(self) -> None:
        self.assertEqual(parse_formal_status("Status: failed\nASSERT_X failed", 1), "failed")
        self.assertEqual(parse_formal_status("DONE (PASS, rc=0)", 0), "passed")
        self.assertEqual(parse_formal_status("solver stopped without classification", None), "inconclusive")

    def test_parse_bmc_failure_names_failing_property(self) -> None:
        transcript = "SBY engine_0: ##   0:00:00  BMC failed!\n"

        self.assertEqual(
            parse_failed_assertions(transcript, fallback_name="drop_safety"),
            ["drop_safety"],
        )

    def test_checked_ratio_is_computed_correctly(self) -> None:
        metrics = formal_coverage_metrics(
            {
                "checked": [{"obligation_id": "A"}, {"obligation_id": "B"}],
                "report_only": [{"obligation_id": "C"}],
                "placeholder": [{"obligation_id": "D"}],
                "unsupported": [],
            }
        )

        self.assertEqual(metrics["total_obligations"], 4)
        self.assertEqual(metrics["checked_obligations"], 2)
        self.assertEqual(metrics["report_only_obligations"], 1)
        self.assertEqual(metrics["placeholder_obligations"], 1)
        self.assertAlmostEqual(metrics["checked_ratio"], 0.5)
        self.assertAlmostEqual(metrics["required_checked_ratio"], 2 / 3, places=6)

    def test_placeholder_obligations_do_not_masquerade_as_checked(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "event_pipeline.trama").read_text(encoding="utf-8")),
            entry="pipeline",
        )
        categories = collect_formal_properties(graph)

        placeholder_ids = {item["obligation_id"] for item in categories["placeholder"]}
        checked_ids = {item["obligation_id"] for item in categories["checked"]}
        self.assertIn("FILTER_PRODUCES_ZERO_OR_ONE", placeholder_ids)
        self.assertNotIn("FILTER_PRODUCES_ZERO_OR_ONE", checked_ids)

    def test_report_only_obligations_are_listed_but_not_asserted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            report_only_ids = {
                item["obligation_id"] for item in data["report_only_obligations"]
            }
            sva = (out_dir / "properties.sv").read_text(encoding="utf-8")

        self.assertIn("MINIPIPE_FINAL_STATE_MATCHES_SEQUENTIAL_SEMANTICS", report_only_ids)
        self.assertNotIn(
            "assert property (execute_alu_0_MINIPIPE_FINAL_STATE_MATCHES_SEQUENTIAL_SEMANTICS)",
            sva,
        )

    def test_formal_json_distinguishes_incomplete_from_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"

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
                return_value={"sby": "/usr/bin/sby", "yosys": "/usr/bin/yosys", "boolector": "/usr/bin/boolector"},
            ), patch("trama.formal._run_command", side_effect=fake_run):
                code = main(
                    [
                        str(ROOT / "examples" / "fork.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "incomplete")
            self.assertTrue(data["placeholder_obligations"])
            self.assertIn("formal_coverage", data)
            self.assertGreater(data["formal_coverage"]["placeholder_obligations"], 0)
            self.assertTrue(data["formal_summary"]["incomplete"])

    def test_mocked_all_checked_no_fail_result_becomes_passed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"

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

            fake_properties = {
                "assert": [{"obligation_id": "FORK_DUPLICATES_EXACTLY_ONCE"}],
                "assume": [],
                "cover": [],
                "report_only": [],
                "checked": [{"obligation_id": "FORK_DUPLICATES_EXACTLY_ONCE"}],
                "placeholder": [],
                "unsupported": [],
            }

            with patch(
                "trama.formal.discover_formal_tools",
                return_value={"sby": "/usr/bin/sby", "yosys": "/usr/bin/yosys", "boolector": "/usr/bin/boolector"},
            ), patch("trama.formal.collect_formal_properties", return_value=fake_properties), patch(
                "trama.formal._run_command",
                side_effect=fake_run,
            ):
                code = main(
                    [
                        str(ROOT / "examples" / "fork.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "passed")
            self.assertEqual(data["formal_coverage"]["checked_ratio"], 1.0)
            self.assertEqual(data["formal_coverage"]["required_checked_ratio"], 1.0)

    def test_formal_json_distinguishes_failed_from_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"

            def fake_run(command, cwd, eda_backend, timeout):
                is_fork = command[-1] == "fork2_safety.sby"
                return {
                    "command": command,
                    "returncode": 2 if is_fork else 0,
                    "stdout": "BMC failed!\n" if is_fork else "DONE (PASS, rc=0)\n",
                    "stderr": "",
                    "backend": eda_backend or "native",
                    "duration_seconds": 0.0,
                    "timed_out": False,
                }

            with patch(
                "trama.formal.discover_formal_tools",
                return_value={"sby": "/usr/bin/sby", "yosys": "/usr/bin/yosys", "boolector": "/usr/bin/boolector"},
            ), patch("trama.formal._run_command", side_effect=fake_run):
                code = main(
                    [
                        str(ROOT / "examples" / "fork.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "failed")
            self.assertIn("fork2_safety", data["failed_properties"])
            self.assertEqual(data["formal_coverage"]["failed_obligations"], 1)
            self.assertEqual(data["failed_assertions"][0]["classification"], "checked_safety_harness")

    def test_priority_component_harness_artifacts_are_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "merge"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "merge.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            formal_dir = out_dir / "formal"
            self.assertTrue((formal_dir / "buffer_safety.sv").exists())
            self.assertTrue((formal_dir / "fork2_safety.sv").exists())
            self.assertTrue((formal_dir / "join2_safety.sv").exists())
            self.assertTrue((formal_dir / "join3_safety.sv").exists())
            self.assertTrue((formal_dir / "drop_safety.sv").exists())
            self.assertTrue((formal_dir / "merge2_safety.sv").exists())

    def test_real_formal_tool_attempts_tiny_component_check_when_available(self) -> None:
        tools = discover_formal_tools()
        if "sby" not in tools:
            self.skipTest("no formal tool available")
        compatibility = formal_toolchain_compatibility(tools)
        if compatibility and compatibility["status"] == "incompatible":
            self.skipTest("installed formal toolchain is incompatible")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"
            code = main(
                [
                    str(ROOT / "examples" / "fork.trama"),
                    "--formal",
                    "--formal-depth",
                    "1",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertTrue(data["command_lines"])
            self.assertTrue(any("fork2_safety.sby" in command for command in data["command_lines"]))

    def test_formal_json_contains_v15_lifecycle_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--formal",
                        "--formal-timeout",
                        "3",
                        "-o",
                        str(out_dir),
                    ]
                )

            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["formal_timeout"], 3)
            self.assertIn("backend", data)
            self.assertIn("metadata", data)
            self.assertIn("properties", data)


if __name__ == "__main__":
    unittest.main()
