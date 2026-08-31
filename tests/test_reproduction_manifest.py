from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReproductionManifestTests(unittest.TestCase):
    def test_manifest_hashes_present_artifacts_and_records_missing_ones(self) -> None:
        spec = importlib.util.spec_from_file_location("manifest", ROOT / "scripts" / "collect_reproduction_manifest.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "build/testcpu/simulation.json"
            path.parent.mkdir(parents=True)
            path.write_text('{"ok": true}\n', encoding="utf-8")
            result = module.collect_manifest(root)
            self.assertEqual(len(result["artifact_hashes"]["build/testcpu/simulation.json"]["sha256"]), 64)
            self.assertIsNone(result["artifact_hashes"]["build/testcpu_formal/formal.json"]["sha256"])
            self.assertIn("build/bundled_data_formal/PASS", result["artifact_hashes"])
            self.assertIn("build/testcpu/reset_recovery.json", result["artifact_hashes"])
            self.assertIn("build/testcpu_synth/asic/constraints/async_constraints.json", result["artifact_hashes"])
