from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.cli import main


ROOT = Path(__file__).resolve().parents[1]


class TraceabilityTests(unittest.TestCase):
    def test_every_testcpu_obligation_links_all_generated_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "testcpu"
            code = main([str(ROOT / "examples" / "testcpu.trama"), "--simulate", str(ROOT / "examples" / "testcpu.inputs.json"), "--trace", "-o", str(out)])
            self.assertEqual(code, 0)
            matrix = json.loads((out / "traceability.json").read_text(encoding="utf-8"))
            self.assertEqual(matrix["status"], "passed")
            self.assertEqual(matrix["summary"]["total"], matrix["summary"]["aligned"])
            self.assertGreater(matrix["summary"]["total"], 20)
            self.assertTrue(all(row["source_file"].endswith("testcpu.trama") for row in matrix["rows"]))
            self.assertTrue(all(row["formal_result_category"] == "not_run" for row in matrix["rows"]))

    def test_traceability_is_generated_without_simulation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "merge"
            self.assertEqual(main([str(ROOT / "examples" / "merge.trama"), "-o", str(out)]), 0)
            matrix = json.loads((out / "traceability.json").read_text(encoding="utf-8"))
            self.assertEqual(matrix["status"], "passed")
