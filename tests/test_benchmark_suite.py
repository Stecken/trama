from __future__ import annotations

import unittest
from pathlib import Path

from trama.benchmark_suite import build_benchmark_suite
from trama.lower import lower_program
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


class BenchmarkSuiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        path = ROOT / "examples" / "testcpu.trama"
        memory_path = ROOT / "examples" / "testcpu_load_store.trama"
        cls.report = build_benchmark_suite(
            lower_program(parse_program(path.read_text(encoding="utf-8")), entry="testcpu"),
            lower_program(parse_program(memory_path.read_text(encoding="utf-8")), entry="testcpu"),
        )

    def test_suite_covers_favorable_and_adverse_workloads(self) -> None:
        self.assertEqual(self.report["status"], "passed_diagnostic")
        self.assertEqual(set(self.report["cases"]), {"arithmetic_dense", "arithmetic_sparse", "memory_burst", "control_adversarial", "mixed_burst"})
        self.assertTrue(all(case["reference_match"] for case in self.report["cases"].values()))

    def test_breakdown_and_all_sensitivity_dimensions_are_published(self) -> None:
        self.assertGreater(self.report["breakdown"]["total_operator_energy_units"], 0)
        sensitivity = self.report["sensitivity"]
        self.assertEqual([row["capacity"] for row in sensitivity["buffer_capacity"]], [1, 2, 4, 8])
        self.assertEqual(len(sensitivity["merge_contention"]), 5)
        self.assertEqual(len(sensitivity["abstract_delay_scale"]), 4)
        self.assertEqual(len(sensitivity["event_rate"]), 5)

    def test_suite_does_not_claim_physical_superiority(self) -> None:
        self.assertFalse(self.report["boundary_analysis"]["physical_superiority_supported"])
        self.assertIn("diagnostic_only", self.report["boundary_analysis"]["status"])
