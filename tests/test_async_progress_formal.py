from __future__ import annotations

import unittest
from pathlib import Path

from trama.components import component_instance_for_node, emit_component_library
from trama.model import Node


ROOT = Path(__file__).resolve().parents[1]


class AsyncProgressFormalTests(unittest.TestCase):
    def test_fair_merge_uses_round_robin_event_state(self) -> None:
        bundle = emit_component_library()
        self.assertIn("reg next_right", bundle)
        self.assertIn("next_right <= grant[0]", bundle)
        node = Node("merge", "Merge", "merge", metadata={"policy": "Fair"})
        instance = component_instance_for_node(node)
        assert instance is not None
        self.assertEqual(instance.implementation, "held_four_phase_grant")

    def test_progress_harness_states_ready_and_persistence_scope(self) -> None:
        harness = (ROOT / "formal" / "async_progress_formal.sv").read_text(encoding="utf-8")
        self.assertIn("Progress assumptions", harness)
        self.assertIn("merge_ack1 != $past(merge_ack1)", harness)
        self.assertIn("buffer_out_req && buffer_ack", harness)
        self.assertIn("join_out_req && join_ack0 && join_ack1", harness)
