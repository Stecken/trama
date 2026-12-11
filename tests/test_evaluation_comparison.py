from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.evaluation_comparison import build_testcpu_comparison, matched_programmable_results, write_testcpu_comparison


class EvaluationComparisonTests(unittest.TestCase):
    def test_incomparable_physical_metrics_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            self._write(build / "testcpu" / "simulation.json", {"reference_match": True, "instruction_trace": [{}]})
            self._write(build / "testcpu_energy" / "activity.json", {"total_node_firings": 8, "total_channel_transactions": 14})
            self._write(build / "testcpu_energy" / "energy.json", {"estimated_total_energy_units": 10.7})
            self._write(build / "testcpu_baseline" / "sync_baseline.json", {"instruction_count": 1, "cycles": 1, "cycles_per_instruction": 1, "async_state_match": True})
            self._write(build / "testcpu_baseline" / "sync_baseline_stats.json", {"cells": 100})
            self._write(build / "testcpu_synth" / "asic" / "reports" / "synthesis.json", {"area_stat_summary": {"cells": 0}})
            (build / "testcpu_baseline" / "sync_baseline.vcd").write_text("$var wire 1 ! clk $end\n0!\n1!\n", encoding="utf-8")
            (build / "testcpu" / "testcpu_request.vcd").write_text("$var wire 1 ! req $end\n0!\n1!\n", encoding="utf-8")
            result = build_testcpu_comparison(build)
            self.assertTrue(result["metric_validity"]["functional"])
            self.assertFalse(result["metric_validity"]["area"])
            self.assertFalse(result["claim"]["better_than_current_methods_supported"])
            self.assertEqual(result["synchronous"]["vcd_total_toggles"], 1)
            self.assertEqual(result["trama"]["rtl_vcd_total_toggles"], 1)

    def test_writes_json_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            json_path, markdown_path = write_testcpu_comparison(Path(tmp))
            self.assertTrue(json_path.exists())
            self.assertIn("Claim boundary", markdown_path.read_text(encoding="utf-8"))

    def test_physical_ratios_require_two_matching_validated_capture_windows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            sample = {"status": "estimated", "instructions": 9, "elapsed_ns": 450, "energy_pj_per_instruction": 10}
            power = {"request": sample, "baseline": sample | {"energy_pj_per_instruction": 20}}
            pair = {"routed_simulation": {"passed": True, "profiles": {"dense": {
                        "retirements": 9, "cycles": 9, "period_ns": 50}}},
                    "power": {"dense": power}}
            evidence = {"matched_program_pair": pair, "layouts": {f"program_{v}": {"status": "routed", "platform": "nangate45"}
                                                                  for v in ("request", "baseline")}}
            path = build / "openroad/evidence.json"
            self._write(path, evidence)
            self.assertEqual(matched_programmable_results(build)["profiles"]["dense"]["energy_ratio_request_over_baseline"], 0.5)
            power["baseline"]["elapsed_ns"] = 500
            self._write(path, evidence)
            self.assertEqual(matched_programmable_results(build)["profiles"], {})

            intervals = [50] * 257 + [650] * 3
            run = {"retirements": 260, "period_ns": 50, "cycles": sum(intervals) // 50,
                   "retirement_latency_ns": {"intervals": intervals}}
            pair["retirement_latency"] = {"passed": True, "fixture": "testcpu_latency.inputs.json",
                                          "profiles": {"burst": run}}
            self._write(path, evidence)
            self.assertEqual(matched_programmable_results(build)["retirement_latency"]["burst"]["p99_ns"], 650)
            intervals.pop()
            self._write(path, evidence)
            self.assertEqual(matched_programmable_results(build)["retirement_latency"], {})

    @staticmethod
    def _write(path: Path, value: dict[str, object]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
