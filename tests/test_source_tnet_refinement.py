from __future__ import annotations

import unittest

from trama.lower import lower_program
from trama.simulator import simulate_tnet
from trama.source_parser import parse_source_program
from trama.source_reference import evaluate_source_pipeline


class SourceTNetRefinementTests(unittest.TestCase):
    CASES = (
        ("input |> map(fn x => x + 3) |> buffer(depth=2) |> filter(fn x => x > 5)", [0, 1, 2, 3, 4]),
        ("input |> delay(init=7) |> map(fn x => x * 2)", [1, 2, 3]),
        ("input |> scan(init=0, fn=fn (s, x) => s + x)", [1, 2, 3, 4]),
        ("input |> reduce(size=2, fn=fn (a, b) => a + b)", [1, 2, 3, 4]),
        ("input |> window(size=2)", [1, 2, 3, 4]),
        ("input |> iterate(count=3, fn=fn x => x + 1)", [5, 10]),
        ("input |> feedback(init=10, limit=3, fn=fn (s, x) => s + x)", [1, 2, 3]),
    )

    def test_independent_source_reference_matches_tnet(self) -> None:
        for body, values in self.CASES:
            source = f"fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> {{ {body} }}"
            source_program = parse_source_program(source)
            expected = evaluate_source_pipeline(source_program, "pipeline", values)
            graph = lower_program(source_program.legacy_program, entry="pipeline")
            actual = simulate_tnet(graph, {"input": values}).outputs["output"]
            self.assertEqual(actual, expected, body)
