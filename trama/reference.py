from __future__ import annotations

from typing import Any

from .diagnostics import TramaError


class ReferenceError(TramaError):
    pass


SUPPORTED_MINIPIPE_OPS = {
    "Nop",
    "MovImm",
    "AddImm",
    "Add",
    "Sub",
    "And",
    "Or",
    "Xor",
    "AndImm",
}


def execute_minipipe_reference(
    program: list[dict[str, Any]],
    initial_registers: dict[str, int] | None = None,
) -> dict[str, int]:
    registers = {str(key): int(value) for key, value in (initial_registers or {}).items()}

    for instr in program:
        decoded = decode_instruction(instr)
        result = execute_decoded_instruction(decoded, registers)
        registers[str(result["rd"])] = int(result["value"])

    return dict(sorted(registers.items(), key=lambda item: int(item[0])))


def decode_instruction(instr: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(instr, dict):
        raise ReferenceError(f"instruction must be an object, found {instr!r}")
    op = instr.get("op")
    if op not in SUPPORTED_MINIPIPE_OPS:
        raise ReferenceError(f"unknown instruction op: {op}")

    if op == "Nop":
        return {"op": "Nop", "rd": 0}

    decoded: dict[str, Any] = {"op": op, "rd": _reg_id(instr.get("rd"), "rd")}
    if op in {"AddImm", "Add", "Sub", "And", "Or", "Xor", "AndImm"}:
        decoded["rs1"] = _reg_id(instr.get("rs1"), "rs1")
    if op in {"Add", "Sub", "And", "Or", "Xor"}:
        decoded["rs2"] = _reg_id(instr.get("rs2"), "rs2")
    if op in {"MovImm", "AddImm", "AndImm"}:
        decoded["imm"] = int(instr.get("imm", 0))
    return decoded


def read_operands(decoded: dict[str, Any], registers: dict[str, int]) -> dict[str, Any]:
    operands = dict(decoded)
    if "rs1" in decoded:
        operands["rs1_value"] = int(registers.get(str(decoded["rs1"]), 0))
    if "rs2" in decoded:
        operands["rs2_value"] = int(registers.get(str(decoded["rs2"]), 0))
    return operands


def execute_operands(operands: dict[str, Any]) -> dict[str, int]:
    op = operands.get("op")
    rd = _reg_id(operands.get("rd"), "rd")
    if op == "Nop":
        value = 0
    elif op == "MovImm":
        value = int(operands["imm"])
    elif op == "AddImm":
        value = int(operands["rs1_value"]) + int(operands["imm"])
    elif op == "Add":
        value = int(operands["rs1_value"]) + int(operands["rs2_value"])
    elif op == "Sub":
        value = int(operands["rs1_value"]) - int(operands["rs2_value"])
    elif op == "And":
        value = int(operands["rs1_value"]) & int(operands["rs2_value"])
    elif op == "Or":
        value = int(operands["rs1_value"]) | int(operands["rs2_value"])
    elif op == "Xor":
        value = int(operands["rs1_value"]) ^ int(operands["rs2_value"])
    elif op == "AndImm":
        value = int(operands["rs1_value"]) & int(operands["imm"])
    else:
        raise ReferenceError(f"unknown instruction op: {op}")
    return {"rd": rd, "value": value & 0xFFFFFFFF}


def execute_decoded_instruction(
    decoded: dict[str, Any],
    registers: dict[str, int],
) -> dict[str, int]:
    return execute_operands(read_operands(decoded, registers))


def _reg_id(value: Any, name: str) -> int:
    if value is None:
        raise ReferenceError(f"missing register id: {name}")
    reg_id = int(value)
    if reg_id < 0 or reg_id > 31:
        raise ReferenceError(f"register id {name} out of range 0..31: {reg_id}")
    return reg_id
