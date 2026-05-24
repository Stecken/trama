from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.activity import ActivityError, evaluate_activity
from trama.cli import main
from trama.lower import lower_program
from trama.parser import parse_program
from trama.simulator import simulate_tnet


ROOT = Path(__file__).resolve().parents[1]


class ActivityEnergyTests(unittest.TestCase):
    def test_minipipe_activity_json_is_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe_energy"
            code = main(
                [
                    str(ROOT / "examples" / "minipipe.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "minipipe.inputs.json"),
                    "--activity",
                    "--energy",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            activity = json.loads((out_dir / "activity.json").read_text(encoding="utf-8"))
            self.assertGreater(activity["total_node_firings"], 0)
            self.assertGreater(activity["trace_length"], 0)
            self.assertEqual(activity["service_calls"]["regs0.write"], 4)

    def test_minipipe_energy_json_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_a = Path(tmp) / "a"
            out_b = Path(tmp) / "b"
            args = [
                str(ROOT / "examples" / "minipipe.trama"),
                "--simulate",
                str(ROOT / "examples" / "minipipe.inputs.json"),
                "--activity",
                "--energy",
            ]

            self.assertEqual(main(args + ["-o", str(out_a)]), 0)
            self.assertEqual(main(args + ["-o", str(out_b)]), 0)

            energy_a = json.loads((out_a / "energy.json").read_text(encoding="utf-8"))
            energy_b = json.loads((out_b / "energy.json").read_text(encoding="utf-8"))
            self.assertEqual(
                energy_a["estimated_total_energy_units"],
                energy_b["estimated_total_energy_units"],
            )
            self.assertEqual(energy_a["energy_per_instruction"], energy_b["energy_per_instruction"])

    def test_report_includes_activity_and_energy_sections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "minipipe_energy"
            main(
                [
                    str(ROOT / "examples" / "minipipe.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "minipipe.inputs.json"),
                    "--activity",
                    "--energy",
                    "-o",
                    str(out_dir),
                ]
            )

            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertIn("Activity Evaluation:", report)
            self.assertIn("Energy Evaluation:", report)

    def test_custom_energy_model_changes_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            default_out = tmp_path / "default"
            custom_out = tmp_path / "custom"
            custom_model = tmp_path / "model.json"
            custom_model.write_text('{"regfile_write_cost": 30.0}\n', encoding="utf-8")

            base_args = [
                str(ROOT / "examples" / "minipipe.trama"),
                "--simulate",
                str(ROOT / "examples" / "minipipe.inputs.json"),
                "--activity",
                "--energy",
            ]
            self.assertEqual(main(base_args + ["-o", str(default_out)]), 0)
            self.assertEqual(
                main(base_args + ["--energy-model", str(custom_model), "-o", str(custom_out)]),
                0,
            )

            default_energy = json.loads((default_out / "energy.json").read_text(encoding="utf-8"))
            custom_energy = json.loads((custom_out / "energy.json").read_text(encoding="utf-8"))
            self.assertNotEqual(
                default_energy["estimated_total_energy_units"],
                custom_energy["estimated_total_energy_units"],
            )

    def test_activity_requires_simulation_trace(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "minipipe.trama").read_text(encoding="utf-8")),
            entry="minipipe",
        )
        fixture = json.loads((ROOT / "examples" / "minipipe.inputs.json").read_text(encoding="utf-8"))
        simulation = simulate_tnet(graph, fixture, trace=False)

        with self.assertRaises(ActivityError):
            evaluate_activity(graph, simulation, "examples/minipipe.trama", "minipipe")

    def test_activity_cli_requires_simulation_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code = main(
                [
                    str(ROOT / "examples" / "minipipe.trama"),
                    "--activity",
                    "-o",
                    str(Path(tmp) / "out"),
                ]
            )

            self.assertEqual(code, 1)

    def test_event_pipeline_energy_runs_without_vcd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "event_pipeline_energy"
            code = main(
                [
                    str(ROOT / "examples" / "event_pipeline.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "event_pipeline.inputs.json"),
                    "--activity",
                    "--energy",
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            activity = json.loads((out_dir / "activity.json").read_text(encoding="utf-8"))
            self.assertEqual(activity["vcd_activity"]["status"], "unavailable")
            vcd_activity = json.loads((out_dir / "vcd_activity.json").read_text(encoding="utf-8"))
            self.assertEqual(vcd_activity["status"], "unavailable")

    def test_vcd_activity_json_is_generated_when_vcd_is_provided(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "minipipe_energy"
            vcd = tmp_path / "signals.vcd"
            vcd.write_text(
                "\n".join(
                    [
                        "$date today $end",
                        "$scope module top $end",
                        "$var wire 1 ! req $end",
                        "$upscope $end",
                        "$enddefinitions $end",
                        "#0",
                        "0!",
                        "#1",
                        "1!",
                        "#2",
                        "0!",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            code = main(
                [
                    str(ROOT / "examples" / "minipipe.trama"),
                    "--simulate",
                    str(ROOT / "examples" / "minipipe.inputs.json"),
                    "--activity",
                    "--vcd",
                    str(vcd),
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            vcd_activity = json.loads((out_dir / "vcd_activity.json").read_text(encoding="utf-8"))
            self.assertEqual(vcd_activity["status"], "parsed")
            self.assertEqual(vcd_activity["total_toggles"], 2)


if __name__ == "__main__":
    unittest.main()
