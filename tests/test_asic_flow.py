from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama import __version__
from trama.cli import main


ROOT = Path(__file__).resolve().parents[1]


class ASICFlowPrototypeTests(unittest.TestCase):
    def test_asic_flow_generates_project_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--asic-flow",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            self.assertTrue((out_dir / "asic" / "src").is_dir())
            self.assertTrue((out_dir / "asic" / "tb").is_dir())
            self.assertTrue((out_dir / "asic" / "constraints").is_dir())
            self.assertTrue((out_dir / "asic" / "flow").is_dir())
            self.assertTrue((out_dir / "asic" / "reports").is_dir())

    def test_asic_flow_json_is_skipped_when_no_tool_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--asic-flow",
                        "-o",
                        str(out_dir),
                    ]
                )

            data = json.loads(
                (out_dir / "asic" / "reports" / "asic_flow.json").read_text(encoding="utf-8")
            )
            self.assertEqual(data["status"], "skipped")
            self.assertEqual(data["reason"], "no supported ASIC flow tool found")
            self.assertEqual(data["version"], __version__)

    def test_require_asic_flow_fails_cleanly_when_no_tool_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--require-asic-flow",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 1)
            data = json.loads(
                (out_dir / "asic" / "reports" / "asic_flow.json").read_text(encoding="utf-8")
            )
            self.assertEqual(data["status"], "skipped")

    def test_generated_sources_and_filelist_are_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "merge"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}):
                main([str(ROOT / "examples" / "merge.trama"), "--asic-flow", "-o", str(out_dir)])

            self.assertTrue((out_dir / "asic" / "src" / "top.sv").exists())
            self.assertTrue((out_dir / "asic" / "src" / "async_components.sv").exists())
            self.assertTrue((out_dir / "asic" / "src" / "properties.sv").exists())
            filelist = (out_dir / "asic" / "flow" / "filelist.f").read_text(encoding="utf-8")
            self.assertIn("../src/top.sv", filelist)
            self.assertIn("../src/async_components.sv", filelist)
            self.assertIn("../src/properties.sv", filelist)

    def test_async_timing_assumptions_are_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}):
                main([str(ROOT / "examples" / "fork.trama"), "--asic-flow", "-o", str(out_dir)])

            timing_doc = (
                out_dir / "asic" / "constraints" / "README_TIMING_ASSUMPTIONS.md"
            ).read_text(encoding="utf-8")
            sdc = (out_dir / "asic" / "constraints" / "async_assumptions.sdc").read_text(
                encoding="utf-8"
            )
            self.assertIn("bundled-data", timing_doc)
            self.assertIn("no global source clock", timing_doc)
            constraints = json.loads(
                (out_dir / "asic" / "constraints" / "async_constraints.json").read_text(encoding="utf-8")
            )
            self.assertIn("channel-derived", sdc)
            self.assertIn("set_max_delay", sdc)
            self.assertIn("set_min_delay", sdc)
            self.assertEqual(constraints["status"], "passed_static_audit")
            self.assertTrue(all(row["required_margin_ns"] > 0 for row in constraints["channels"]))
            self.assertFalse(constraints["post_route_verified"])

    def test_report_includes_asic_flow_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            with patch("trama.asic_flow.discover_asic_tools", return_value={}):
                main(
                    [
                        str(ROOT / "examples" / "minipipe.trama"),
                        "--asic-flow",
                        "-o",
                        str(out_dir),
                    ]
                )

            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertIn("ASIC Flow Prototype:", report)
            self.assertIn("ASIC artifacts generated: yes", report)
            self.assertIn("run status: skipped", report)
            self.assertIn("constraints generated:", report)

    def test_asic_flow_tool_none_marks_project_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe"
            code = main(
                [
                    str(ROOT / "examples" / "minipipe.trama"),
                    "--asic-flow",
                    "--asic-flow-tool",
                    "none",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            data = json.loads(
                (out_dir / "asic" / "reports" / "asic_flow.json").read_text(encoding="utf-8")
            )
            self.assertEqual(data["status"], "generated")
            self.assertEqual(data["selected_tool"], "none")


if __name__ == "__main__":
    unittest.main()
