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

    def test_memory_and_control_fuzzing(self) -> None:
        def compile_example(name: str):
            return lower_program(parse_program((ROOT / "examples" / name).read_text(encoding="utf-8")), entry="testcpu")
        result = fuzz_testcpu(
            compile_example("testcpu.trama"), seed=23, cases=12, max_instructions=5,
            memory_graph=compile_example("testcpu_load_store.trama"),
            control_graph=compile_example("testcpu_branch.trama"),
            graph_cases=4,
        )
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["memory_cases"], 3)
        self.assertEqual(result["control_cases"], 3)
        self.assertEqual(result["graph_cases"], 4)
        self.assertGreater(result["graph_stage_histogram"]["Map"], 0)
        self.assertTrue({"Load", "Store", "Beq", "Bne", "Jump"}.intersection(result["covered_opcodes"]))
