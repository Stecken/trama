from __future__ import annotations

import unittest
from pathlib import Path

from trama.fuzzing import fuzz_testcpu
from trama.lower import lower_program
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


class FuzzingTests(unittest.TestCase):
    def test_differential_fuzzing_and_mutations_pass(self) -> None:
        source = (ROOT / "examples" / "testcpu.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="testcpu")
        result = fuzz_testcpu(graph, seed=17, cases=25, max_instructions=12)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["failures"], [])
        self.assertEqual(result["mutations_detected"], result["mutations_total"])
        self.assertGreaterEqual(len(result["covered_opcodes"]), 6)

    def test_seed_is_reproducible(self) -> None:
        source = (ROOT / "examples" / "testcpu.trama").read_text(encoding="utf-8")
        graph = lower_program(parse_program(source), entry="testcpu")
        first = fuzz_testcpu(graph, seed=5, cases=5, max_instructions=4)
        second = fuzz_testcpu(graph, seed=5, cases=5, max_instructions=4)
        self.assertEqual(first, second)
