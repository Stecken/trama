from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.proof_scope import SCOPED_PROOFS, collect_scoped_formal_completeness


class ProofScopeTests(unittest.TestCase):
    def test_scoped_claim_is_complete_only_when_every_named_proof_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            for relative in SCOPED_PROOFS.values():
                path = build / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            formal = build / "testcpu_formal" / "formal.json"
            formal.parent.mkdir()
            formal.write_text(
                json.dumps({"status": "incomplete", "report_only_obligations": [{"obligation_id": "GLOBAL", "reason": "deferred"}]}),
                encoding="utf-8",
            )
            result = collect_scoped_formal_completeness(build)
            self.assertEqual(result["status"], "complete")
            self.assertEqual(result["included_report_only_obligations"], 0)
            self.assertEqual(result["excluded_global_obligations"][0]["obligation_id"], "GLOBAL")

    def test_missing_proof_keeps_scoped_claim_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = collect_scoped_formal_completeness(Path(tmp))
            self.assertEqual(result["status"], "incomplete")
