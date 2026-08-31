from __future__ import annotations

import json
import unittest
from pathlib import Path

from trama.emit import estimate_width
from trama.parser import parse_program
from trama.testcpu_layout import TESTCPU_INSTR_WIDTH, pack_testcpu_instruction, unpack_testcpu_instruction
from trama.testcpu_reference import decode_testcpu_instruction


ROOT = Path(__file__).resolve().parents[1]


class TestCPULayoutTests(unittest.TestCase):
    def test_every_fixture_instruction_round_trips(self) -> None:
        fixtures = ROOT.glob("examples/testcpu*.inputs.json")
        for fixture_path in fixtures:
            fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
            for instruction in fixture["instrs"]:
                expected = decode_testcpu_instruction(instruction)
                expected.pop("source_op", None)
                expected.pop("tiny_riscv", None)
                self.assertEqual(decode_testcpu_instruction(unpack_testcpu_instruction(pack_testcpu_instruction(instruction))), expected)

    def test_negative_immediate_round_trips(self) -> None:
        instruction = {"op": "AddImm", "rd": 3, "rs1": 2, "imm": -17}
        self.assertEqual(unpack_testcpu_instruction(pack_testcpu_instruction(instruction)), instruction)

    def test_source_type_width_matches_layout(self) -> None:
        program = parse_program((ROOT / "examples" / "testcpu.trama").read_text(encoding="utf-8"))
        self.assertEqual(estimate_width("Instr", program.types), TESTCPU_INSTR_WIDTH)

    def test_invalid_packed_opcode_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown packed"):
            unpack_testcpu_instruction(15)
