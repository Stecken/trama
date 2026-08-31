from __future__ import annotations

from typing import Any

from .testcpu_reference import decode_testcpu_instruction


TESTCPU_OPCODE = {
    "Nop": 0,
    "MovImm": 1,
    "Add": 2,
    "AddImm": 3,
    "Sub": 4,
    "And": 5,
    "Or": 6,
    "Xor": 7,
    "Load": 8,
    "Store": 9,
    "Jump": 10,
    "Beq": 11,
    "Bne": 12,
}
TESTCPU_OPCODE_NAME = {value: key for key, value in TESTCPU_OPCODE.items()}
TESTCPU_INSTR_WIDTH = 59


def pack_testcpu_instruction(instruction: dict[str, Any]) -> int:
    """Pack the architectural instruction fields into the documented 59-bit RTL layout."""
    decoded = decode_testcpu_instruction(instruction)
    op = str(decoded["op"])
    rs1 = decoded.get("rs1", decoded.get("base", 0))
    rs2 = decoded.get("rs2", decoded.get("rs", 0))
    imm = decoded.get("imm", decoded.get("offset", 0))
    return (
        TESTCPU_OPCODE[op]
        | (int(decoded.get("rd", 0)) << 4)
        | (int(rs1) << 9)
        | (int(rs2) << 14)
        | ((int(imm) & 0xFFFFFFFF) << 19)
        | (int(decoded.get("target", 0)) << 51)
    )


def unpack_testcpu_instruction(word: int) -> dict[str, int | str]:
    if word < 0 or word >= (1 << TESTCPU_INSTR_WIDTH):
        raise ValueError(f"TestCPU instruction does not fit {TESTCPU_INSTR_WIDTH} bits")
    opcode = word & 0xF
    if opcode not in TESTCPU_OPCODE_NAME:
        raise ValueError(f"unknown packed TestCPU opcode: {opcode}")
    op = TESTCPU_OPCODE_NAME[opcode]
    rd = (word >> 4) & 0x1F
    rs1 = (word >> 9) & 0x1F
    rs2 = (word >> 14) & 0x1F
    imm_u = (word >> 19) & 0xFFFFFFFF
    imm = imm_u - (1 << 32) if imm_u & (1 << 31) else imm_u
    target = (word >> 51) & 0xFF
    if op == "Nop":
        return {"op": op}
    if op == "MovImm":
        return {"op": op, "rd": rd, "imm": imm}
    if op == "AddImm":
        return {"op": op, "rd": rd, "rs1": rs1, "imm": imm}
    if op == "Load":
        return {"op": op, "rd": rd, "base": rs1, "offset": imm}
    if op == "Store":
        return {"op": op, "rs": rs2, "base": rs1, "offset": imm}
    if op == "Jump":
        return {"op": op, "target": target}
    if op in {"Beq", "Bne"}:
        return {"op": op, "rs1": rs1, "rs2": rs2, "target": target}
    return {"op": op, "rd": rd, "rs1": rs1, "rs2": rs2}
