from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from trama import __version__
from trama.cli import main


ROOT = Path(__file__).resolve().parents[1]


def _load_summary_module():
    path = ROOT / "scripts" / "collect_artifact_summary.py"
    spec = importlib.util.spec_from_file_location("collect_artifact_summary", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load collect_artifact_summary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ArtifactReleaseTests(unittest.TestCase):
    def test_reproduce_script_exists_and_is_executable(self) -> None:
        script = ROOT / "scripts" / "reproduce_testcpu.sh"

        self.assertTrue(script.exists())
        self.assertIn("examples/testcpu.trama", script.read_text(encoding="utf-8"))
        if os.name == "posix":
            self.assertTrue(os.access(script, os.X_OK))

    def test_artifact_summary_script_parses_json_fixtures(self) -> None:
        module = _load_summary_module()
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            (build / "testcpu").mkdir(parents=True)
            (build / "testcpu_energy").mkdir(parents=True)
            (build / "testcpu_baseline").mkdir(parents=True)
            (build / "testcpu_hdl").mkdir(parents=True)
            (build / "testcpu_synth" / "asic" / "reports").mkdir(parents=True)
            (build / "testcpu_formal").mkdir(parents=True)

            (build / "testcpu" / "simulation.json").write_text(
                json.dumps(
                    {
                        "reference_match": True,
                        "final_register_state": {"regs0": {"0": 0, "1": 10}},
                        "reference_final_register_state": {"regs0": {"0": 0, "1": 10}},
                        "instruction_trace": [{"instr": {"op": "MovImm"}}],
                        "writeback_trace": [{"register_id": 1}],
                    }
                ),
                encoding="utf-8",
            )
            (build / "testcpu_energy" / "energy.json").write_text(
                json.dumps(
                    {
                        "estimated_total_energy_units": 85.6,
                        "energy_per_instruction": 10.7,
                        "regfile_read_energy_units": 20.0,
                        "regfile_write_energy_units": 24.0,
                        "commit_energy_units": 6.4,
                    }
                ),
                encoding="utf-8",
            )
            (build / "testcpu_baseline" / "sync_baseline.json").write_text(
                json.dumps({"kind": "synchronous_single_issue_reference", "cycles": 8, "cycles_per_instruction": 1.0, "async_state_match": True}),
                encoding="utf-8",
            )
            (build / "testcpu_baseline" / "sync_baseline_stats.json").write_text(
                json.dumps({"status": "parsed", "cells": 6247, "wire_bits": 6526}), encoding="utf-8"
            )
            (build / "testcpu_baseline" / "sync_baseline.vcd").write_text("$enddefinitions $end\n", encoding="utf-8")
            (build / "testcpu_comparison.json").write_text(
                json.dumps({"status": "inconclusive_physical_comparison", "metric_validity": {"functional": True, "area": False, "energy": False}, "claim": {"better_than_current_methods_supported": False}}),
                encoding="utf-8",
            )
            (build / "testcpu_fuzz.json").write_text(
                json.dumps({"status": "passed", "seed": 17, "cases": 25, "memory_cases": 6, "control_cases": 6, "graph_cases": 6, "instruction_total": 100, "mutations_detected": 3, "mutations_total": 3}),
                encoding="utf-8",
            )
            (build / "testcpu_hdl" / "equivalence.json").write_text(
                json.dumps({"status": "passed", "match": True}),
                encoding="utf-8",
            )
            (build / "testcpu_synth" / "asic" / "reports" / "synthesis.json").write_text(
                json.dumps({"status": "synthesis_passed", "selected_tool": "yosys"}),
                encoding="utf-8",
            )
            (build / "testcpu_formal" / "formal.json").write_text(
                json.dumps(
                    {
                        "status": "incomplete",
                        "failed_assertions": [],
                        "formal_coverage": {
                            "checked_ratio": 0.0,
                            "required_checked_ratio": 0.0,
                            "pipeline_checked_ratio": 1.0,
                            "effect_checked_ratio": 1.0,
                        },
                        "formal_completeness": {
                            "status": "not_complete",
                            "claim": "bounded_local_formal_only",
                        },
                        "tool_results": [
                            {"sby_file": "buffer_safety.sby", "status": "passed"},
                            {"sby_file": "fork2_safety.sby", "status": "passed"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (build / "testcpu" / "graph_invariants.json").write_text(
                json.dumps(
                    {
                        "status": "passed",
                        "summary": {"total": 10, "passed": 10, "failed": 0},
                    }
                ),
                encoding="utf-8",
            )
            (build / "testcpu" / "traceability.json").write_text(
                json.dumps({"status": "passed", "summary": {"total": 42, "aligned": 42, "misaligned": 0}}),
                encoding="utf-8",
            )
            (build / "source_tnet_refinement.json").write_text(
                json.dumps({"status": "passed", "claim": "bounded_differential_source_to_tnet_for_pure_linear_core", "seed": 31, "cases": 30, "failures": []}),
                encoding="utf-8",
            )

            summary = module.collect_summary(build)
            json_path, md_path = module.write_summary(summary, build)

            self.assertTrue(json_path.exists())
            self.assertTrue(md_path.exists())
            self.assertTrue(summary["simulation"]["reference_match"])
            self.assertEqual(summary["energy"]["estimated_total_energy_units"], 85.6)
            self.assertTrue(summary["synchronous_baseline"]["async_state_match"])
            self.assertEqual(summary["synchronous_baseline"]["synthesis_cells"], 6247)
            self.assertFalse(summary["comparison"]["better_than_current_methods_supported"])
            self.assertEqual(summary["fuzzing"]["mutations_detected"], 3)
            self.assertEqual(summary["hdl_equivalence"]["status"], "passed")
            self.assertEqual(summary["synthesis"]["status"], "synthesis_passed")
            self.assertEqual(summary["formal"]["failed_assertions_count"], 0)
            self.assertEqual(summary["formal"]["pipeline_checked_ratio"], 1.0)
            self.assertEqual(summary["formal"]["effect_checked_ratio"], 1.0)
            self.assertEqual(summary["formal"]["formal_completeness_status"], "not_complete")
            self.assertEqual(
                summary["formal"]["formal_completeness_claim"],
                "bounded_local_formal_only",
            )
            self.assertTrue(summary["formal"]["all_runnable_local_sby_passed"])
            self.assertEqual(summary["graph_invariants"]["status"], "passed")
            self.assertEqual(summary["graph_invariants"]["passed_checks"], 10)
            self.assertEqual(summary["traceability"]["aligned"], 42)
            self.assertEqual(summary["source_tnet_refinement"]["failures"], 0)
            self.assertIn("simulation_json", summary["artifact_paths"])
            self.assertIn("graph_invariants_json", summary["artifact_paths"])
            self.assertIn("bundled_data_formal_pass", summary["artifact_paths"])
            self.assertIn("reset_recovery_json", summary["artifact_paths"])
            self.assertIn("async_constraints_json", summary["artifact_paths"])

    def test_docs_mention_artifact_limitations(self) -> None:
        paper = (ROOT / "docs" / "PAPER_DRAFT.md").read_text(encoding="utf-8")
        artifact = (ROOT / "docs" / "ARTIFACT_EVALUATION.md").read_text(encoding="utf-8")
        claims = (ROOT / "docs" / "CLAIMS_MATRIX.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")

        combined = "\n".join([paper, artifact, readme])
        self.assertIn("not RISC-V", combined)
        self.assertIn("not a full CPU", combined)
        self.assertIn("abstract units", combined)
        self.assertRegex(claims, r"(?m)^\| Full TestCPU correctness is proven \|[^\n]*\| not supported \|")
        self.assertIn("## Reproduce the TestCPU artifact", readme)
        self.assertIn("docs/CLAIMS_MATRIX.md", readme)

    def test_release_version_is_consistent_across_cli_and_documentation(self) -> None:
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = {attr = "trama.__version__"}', pyproject)
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## [{__version__}]", changelog)
        self.assertTrue((ROOT / "docs/releases" / f"v{__version__}.md").is_file())
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as exit_code:
            main(["--version"])
        self.assertEqual(exit_code.exception.code, 0)
        self.assertEqual(output.getvalue().strip(), f"trama {__version__}")

    def test_prepare_release_preserves_history_and_moves_unreleased_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ("scripts", "trama", "docs/releases"):
                (root / directory).mkdir(parents=True)
            for script in ("prepare_release.py", "check_doc_links.py"):
                shutil.copyfile(ROOT / "scripts" / script, root / "scripts" / script)
            version = root / "trama/__init__.py"
            version.write_text('__version__ = "2.12.3"\n', encoding="utf-8")
            changelog = root / "CHANGELOG.md"
            entries = "- Document the [quick start](README.md#quick-start)."
            history = "## [2.12.3] — 2026-12-01\n\n- Previous release.\n"
            original = f"# Changelog\n\n## [Unreleased]\n\n{entries}\n\n{history}"
            changelog.write_text(original, encoding="utf-8")
            command = [sys.executable, str(root / "scripts/prepare_release.py")]

            for bump, expected in (("major", "3.0.0"), ("minor", "2.13.0"), ("patch", "2.12.4")):
                preview = subprocess.check_output([*command, bump, "--dry-run"], text=True)
                self.assertIn(expected, preview)
            self.assertEqual(changelog.read_text(encoding="utf-8"), original)
            self.assertEqual(list((root / "docs/releases").iterdir()), [])

            subprocess.run([*command, "patch"], check=True, capture_output=True)
            self.assertEqual(version.read_text(encoding="utf-8"), '__version__ = "2.12.4"\n')
            updated = changelog.read_text(encoding="utf-8")
            self.assertIn("## [Unreleased]\n\n## [2.12.4]", updated)
            self.assertIn(entries, updated)
            self.assertIn(history, updated)
            self.assertIn("[2.12.4]: docs/releases/v2.12.4.md", updated)
            notes = (root / "docs/releases/v2.12.4.md").read_text(encoding="utf-8")
            self.assertIn("https://github.com/Stecken/trama/blob/v2.12.4/README.md#quick-start", notes)

            retry = subprocess.run([*command, "patch"], capture_output=True, text=True)
            self.assertNotEqual(retry.returncode, 0)
            self.assertEqual(changelog.read_text(encoding="utf-8"), updated)


if __name__ == "__main__":
    unittest.main()
