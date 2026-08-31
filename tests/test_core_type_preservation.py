from __future__ import annotations

import unittest

from trama.core_semantics import (
    SemanticToken,
    drop_step,
    filter_step,
    fork_step,
    join_step,
    map_step,
    merge_step,
    service_step,
    type_preservation_holds,
)


class CoreTypePreservationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.left = SemanticToken.fresh("left", 1)
        self.right = SemanticToken.fresh("right", 2)

    def test_every_core_operator_has_an_executable_preservation_judgment(self) -> None:
        cases = [
            (map_step(self.left, str), ("UInt<32>",), ("String",), "String"),
            (filter_step(self.left, lambda _: True), ("UInt<32>",), ("UInt<32>",), None),
            (filter_step(self.left, lambda _: False), ("UInt<32>",), (), None),
            (drop_step(self.left), ("UInt<32>",), (), None),
            (fork_step(self.left), ("UInt<32>",), ("UInt<32>", "UInt<32>"), None),
            (join_step((self.left, self.right)), ("UInt<32>", "Bool"), ("(UInt<32>, Bool)",), None),
            (merge_step(self.left, None, "PriorityLeft"), ("UInt<32>",), ("UInt<32>",), None),
            (service_step(self.left, 0, "read")[0], ("Request",), ("Response",), "Response"),
        ]
        for transition, consumed, produced, transformed in cases:
            with self.subTest(operator=transition.operator, produced=produced):
                self.assertTrue(
                    type_preservation_holds(
                        transition,
                        consumed,
                        produced,
                        transformed_type=transformed,
                    )
                )

    def test_merge_rejects_incompatible_input_types(self) -> None:
        transition = merge_step(self.left, None, "PriorityLeft")
        self.assertFalse(
            type_preservation_holds(
                transition,
                ("UInt<32>", "Bool"),
                ("UInt<32>",),
            )
        )
