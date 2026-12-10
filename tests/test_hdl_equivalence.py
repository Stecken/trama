from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.hdl_sim import (
    compare_observables,
    discover_hdl_simulator,
    eda_runtime_env,
    normalize_hdl_observables,
    normalize_tnet_observables,
    run_hdl_equivalence,
)
from trama.lower import lower_program
from trama.parser import parse_program
from trama.simulator import simulate_tnet


ROOT = Path(__file__).resolve().parents[1]


class HDLEquivalenceTests(unittest.TestCase):
    def test_observed_rtl_matches_then_fails_on_modified_data_path(self) -> None:
        if discover_hdl_simulator() is None:
            self.skipTest("no HDL simulator available")
        source = ROOT / "examples" / "elastic_route.trama"
        fixture_path = source.with_suffix(".inputs.json")
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        graph = lower_program(parse_program(source.read_text(encoding="utf-8")), entry="elastic_route")
        simulation = simulate_tnet(graph, fixture)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(main([
                "compile", str(source), "--entry", "elastic_route", "--simulate", str(fixture_path),
                "--require-hdl-sim", "-o", str(out),
            ]), 0)
            original = json.loads((out / "equivalence.json").read_text(encoding="utf-8"))
            self.assertEqual(original["hdl_simulation_summary"]["observables"]["outputs"], simulation.outputs)
            top = out / "top.sv"
            rtl = top.read_text(encoding="utf-8")
            self.assertIn("+ 8'd1", rtl)
            top.write_text(rtl.replace("+ 8'd1", "+ 8'd2"), encoding="utf-8")
            mutant = run_hdl_equivalence(graph, simulation, out, str(source), "elastic_route")
            self.assertEqual(mutant["status"], "failed")
            self.assertIn("outputs", [item["observable"] for item in mutant["differences"]])

    def test_equivalence_json_is_skipped_when_no_hdl_simulator_is_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "counter"
            with patch("trama.hdl_sim.discover_hdl_simulator", return_value=None):
                code = main(
                    [
                        str(ROOT / "examples" / "counter.trama"),
                        "--simulate",
                        str(ROOT / "examples" / "counter.inputs.json"),
                        "--hdl-sim",
                        "--equivalence",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "equivalence.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "skipped")
            self.assertIsNone(data["match"])
            self.assertEqual(data["reason"], "no HDL simulator found")

    def test_report_includes_hdl_simulation_equivalence_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "counter"
            with patch("trama.hdl_sim.discover_hdl_simulator", return_value=None):
                main(
                    [
                        str(ROOT / "examples" / "counter.trama"),
                        "--simulate",
                        str(ROOT / "examples" / "counter.inputs.json"),
                        "--hdl-sim",
                        "--equivalence",
                        "-o",
                        str(out_dir),
                    ]
                )

            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertIn("HDL Simulation Equivalence:", report)
            self.assertIn("equivalence status: skipped", report)
            self.assertIn("no HDL simulator found", report)

    def test_normalization_compares_matching_observables_as_equal(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "counter.trama").read_text(encoding="utf-8")),
            entry="pipeline",
        )
        result = simulate_tnet(
            graph,
            {"input": [1, 2], "services": {"counter0": {"initial": 0}}},
        )
        tnet = normalize_tnet_observables(result)
        hdl = normalize_hdl_observables(tnet)

        self.assertEqual(compare_observables(tnet, hdl), [])

    def test_normalization_detects_mismatches(self) -> None:
        left = {"outputs": {"output": [1]}, "produced_output_counts": {"output": 1}}
        right = {"outputs": {"output": [2]}, "produced_output_counts": {"output": 1}}

        differences = compare_observables(
            normalize_hdl_observables(left),
            normalize_hdl_observables(right),
        )

        self.assertEqual(len(differences), 1)
        self.assertEqual(differences[0]["observable"], "outputs")

    def test_require_hdl_sim_fails_cleanly_when_no_simulator_is_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "counter"
            with patch("trama.hdl_sim.discover_hdl_simulator", return_value=None):
                code = main(
                    [
                        str(ROOT / "examples" / "counter.trama"),
                        "--simulate",
                        str(ROOT / "examples" / "counter.inputs.json"),
                        "--hdl-sim",
                        "--equivalence",
                        "--require-hdl-sim",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 1)
            data = json.loads((out_dir / "equivalence.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "skipped")
            self.assertEqual(data["reason"], "no HDL simulator found")

    def test_scoop_iverilog_runtime_path_is_added_for_subprocesses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "scoop"
            shim = root / "shims" / "iverilog.EXE"
            app_bin = root / "apps" / "iverilog" / "current" / "bin"
            shim.parent.mkdir(parents=True)
            app_bin.mkdir(parents=True)
            shim.write_text("", encoding="utf-8")

            env = eda_runtime_env([str(shim), "-V"])

        self.assertIn(str(app_bin), env["PATH"])


if __name__ == "__main__":
    unittest.main()
