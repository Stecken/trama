from __future__ import annotations

import unittest

from trama.source_parser import parse_source_program
from trama.source_types import TypeCheckError, typecheck_source_program


def check(source: str):
    return typecheck_source_program(parse_source_program(source), entry="pipeline")


class SourceTypeCapabilityTests(unittest.TestCase):
    def test_advanced_finite_operators_typecheck(self) -> None:
        sources = [
            "fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> delay(init=0) |> scan(init=0, fn=fn (s, x) => s + x) }",
            "fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> reduce(size=2, fn=fn (a, b) => a + b) }",
            "fn pipeline(input: Stream<UInt<32>>) -> Stream<(UInt<32>, UInt<32>)> { input |> window(size=2) }",
            "fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> feedback(init=0, limit=4, fn=fn (s, x) => s + x) |> iterate(count=3, fn=fn x => x + 1) }",
        ]
        for source in sources:
            with self.subTest(source=source):
                self.assertEqual(check(source).status, "passed")

    def test_route_branches_must_both_be_consumed(self) -> None:
        source = """
        fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> {
          let (yes, no) = route(input, fn x => x > 0)
          drop(no)
          yes
        }
        """
        self.assertEqual(check(source).status, "passed")

    def test_implicit_stream_duplication_is_rejected(self) -> None:
        source = """
        fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> {
          let first = input |> map(fn x => x + 1)
          let second = input |> map(fn x => x + 2)
          drop(first)
          second
        }
        """
        with self.assertRaisesRegex(TypeCheckError, "E_LINEAR_USE_AFTER_MOVE"):
            check(source)

    def test_unused_fork_capability_is_rejected(self) -> None:
        source = """
        fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> {
          let (left, right) = fork(input)
          left
        }
        """
        with self.assertRaisesRegex(TypeCheckError, "E_LINEAR_UNUSED"):
            check(source)

    def test_effect_service_arity_and_committed_value_are_checked(self) -> None:
        wrong_arity = "fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> map_effect(fn x => mem0.read()) }"
        with self.assertRaisesRegex(TypeCheckError, "E_ARITY"):
            check(wrong_arity)

        wrong_value = "fn pipeline(input: Stream<Committed<UInt<32>>>) -> Stream<Ack> { input |> map_effect(fn x => mem0.write(0, 7)) }"
        with self.assertRaisesRegex(TypeCheckError, "committed input token"):
            check(wrong_value)

        wrong_projection = "fn pipeline(input: Stream<Committed<ExecResult>>) -> Stream<Ack> { input |> map_effect(fn x => regs0.write(1, x.value)) }"
        with self.assertRaisesRegex(TypeCheckError, "committed input token"):
            check(wrong_projection)
