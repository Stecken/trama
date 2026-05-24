from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.formal import collect_formal_properties
from trama.formal_metrics import (
    HarnessMetricSpec,
    formal_completeness_summary,
    formal_coverage_metrics,
    formal_coverage_with_named_harness_metrics,
)
from trama.lower import lower_program
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


class FormalMetricsTests(unittest.TestCase):
    def test_named_harness_metric_helper_replaces_family_specific_duplication(self) -> None:
        coverage = {
            "incomplete_reason_summary": [],
        }
        result = formal_coverage_with_named_harness_metrics(
            coverage,
            [
                {"status": "passed"},
                {"status": "skipped_tool_missing"},
                {"status": "failed"},
            ],
            HarnessMetricSpec(
                prefix="example",
                checked_ratio_key="example_checked_ratio",
                reason_label="example",
            ),
        )

        self.assertEqual(result["example_harnesses_total"], 3)
        self.assertEqual(result["example_harnesses_checked"], 2)
        self.assertEqual(result["example_harnesses_passed"], 1)
        self.assertEqual(result["example_harnesses_failed"], 1)
        self.assertEqual(result["example_harnesses_skipped"], 1)
        self.assertEqual(result["example_checked_ratio"], round(2 / 3, 6))
        self.assertIn("1 example harness(es) failed", result["incomplete_reason_summary"])

    def test_formal_completeness_remains_not_complete_with_report_only_obligations(self) -> None:
        coverage = {
            "checked_ratio": 0.5,
            "required_checked_ratio": 1.0,
            "placeholder_obligations": 0,
            "unsupported_obligations": 0,
            "report_only_obligations": 2,
            "service_checked_ratio": 1.0,
            "commit_checked_ratio": 1.0,
            "pipeline_checked_ratio": 1.0,
        }

        summary = formal_completeness_summary(
            status="incomplete",
            coverage=coverage,
            failed_assertions=[],
        )

        self.assertEqual(summary["status"], "not_complete")
        self.assertEqual(summary["claim"], "bounded_local_formal_only")
        self.assertIn("2 report-only obligation(s)", " ".join(summary["blockers"]))
        self.assertIn("unbounded liveness/fairness", " ".join(summary["blockers"]))

    def test_formal_coverage_metrics_are_still_deterministic(self) -> None:
        metrics = formal_coverage_metrics(
            {
                "checked": [{"obligation_id": "A"}],
                "report_only": [{"obligation_id": "B"}],
                "placeholder": [],
                "unsupported": [{"obligation_id": "C"}],
            },
            failed_assertions=[{"property": "A"}],
        )

        self.assertEqual(metrics["total_obligations"], 3)
        self.assertEqual(metrics["failed_obligations"], 1)
        self.assertEqual(metrics["checked_ratio"], round(1 / 3, 6))

    def test_report_only_obligations_are_not_double_counted(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "testcpu.trama").read_text(encoding="utf-8")),
            entry="testcpu",
        )
        categories = collect_formal_properties(graph)
        keys = [
            (item["node_id"], item["obligation_id"])
            for item in categories["report_only"]
        ]

        self.assertEqual(len(keys), len(set(keys)))

    def test_formal_json_and_report_expose_completeness_claim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu_formal"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "testcpu.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            formal = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            report = (out_dir / "report.txt").read_text(encoding="utf-8")

        self.assertEqual(formal["formal_completeness"]["status"], "not_complete")
        self.assertEqual(
            formal["formal_completeness"]["claim"],
            "bounded_local_formal_only",
        )
        self.assertIn("formal completeness:", report)
        self.assertIn("claim: bounded_local_formal_only", report)


if __name__ == "__main__":
    unittest.main()
