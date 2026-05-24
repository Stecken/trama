from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.formal import collect_formal_properties, parse_formal_status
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
