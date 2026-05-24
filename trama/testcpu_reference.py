from __future__ import annotations

import copy
from collections import Counter
from typing import Any

from .diagnostics import TramaError


class TestCPUReferenceError(TramaError):
    pass


SUPPORTED_TESTCPU_OPS = {
    "Nop",
    "MovImm",
    "Add",
    "AddImm",
    "Sub",
    "And",
    "Or",
    "Xor",
}


def parse_testcpu_fixture(fixture: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if not isinstance(fixture, dict):
        raise TestCPUReferenceError("TestCPU fixture must be a JSON object")
    program = fixture.get("instrs")
    if not isinstance(program, list):
        raise TestCPUReferenceError("TestCPU fixture must contain an instrs array")
    services = fixture.get("services", {})
    if not isinstance(services, dict):
        services = {}
    regs0 = services.get("regs0", {})
    registers = regs0.get("registers", {}) if isinstance(regs0, dict) else {}
    if not isinstance(registers, dict):
        raise TestCPUReferenceError("regs0.registers must be a JSON object")
    return [copy.deepcopy(instr) for instr in program], _normalize_registers(registers)


def execute_testcpu_fixture(fixture: dict[str, Any]) -> dict[str, int]:
    program, initial_registers = parse_testcpu_fixture(fixture)
    return execute_testcpu_reference(program, initial_registers)


def execute_testcpu_reference(
    program: list[dict[str, Any]],
    initial_registers: dict[str, int] | None = None,
) -> dict[str, int]:
    registers = _normalize_registers(initial_registers or {})

    for instr in program:
        decoded = decode_testcpu_instruction(instr)
        operands = read_testcpu_operands(decoded, registers)
        result = execute_testcpu_operands(operands)
        write_testcpu_result(registers, result)

    registers["0"] = 0
    return dict(sorted(registers.items(), key=lambda item: int(item[0])))


def decode_testcpu_instruction(instr: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(instr, dict):
        raise TestCPUReferenceError(f"instruction must be an object, found {instr!r}")
    op = instr.get("op")
    if op not in SUPPORTED_TESTCPU_OPS:
        raise TestCPUReferenceError(f"unknown instruction op: {op}")

    if op == "Nop":
        return {"op": "Nop", "rd": 0}
    if op == "MovImm":
        return {
            "op": op,
            "rd": _reg_id(instr.get("rd"), "rd"),
            "imm": _imm(instr.get("imm"), "imm"),
        }
    if op == "AddImm":
        return {
            "op": op,
            "rd": _reg_id(instr.get("rd"), "rd"),
            "rs1": _reg_id(instr.get("rs1"), "rs1"),
            "imm": _imm(instr.get("imm"), "imm"),
        }
    return {
        "op": op,
        "rd": _reg_id(instr.get("rd"), "rd"),
        "rs1": _reg_id(instr.get("rs1"), "rs1"),
        "rs2": _reg_id(instr.get("rs2"), "rs2"),
    }


def read_testcpu_operands(decoded: dict[str, Any], registers: dict[str, int]) -> dict[str, Any]:
    operands = dict(decoded)
    if "rs1" in decoded:
        operands["rs1_value"] = read_testcpu_register(registers, decoded["rs1"])
    if "rs2" in decoded:
        operands["rs2_value"] = read_testcpu_register(registers, decoded["rs2"])
    return operands


def execute_testcpu_operands(operands: dict[str, Any]) -> dict[str, int]:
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
    else:
        raise TestCPUReferenceError(f"unknown instruction op: {op}")
    return {"rd": rd, "value": value & 0xFFFFFFFF}


def read_testcpu_register(registers: dict[str, int], reg_id: int) -> int:
    reg = _reg_id(reg_id, "reg")
    if reg == 0:
        return 0
    return int(registers.get(str(reg), 0))


def write_testcpu_result(registers: dict[str, int], result: dict[str, Any]) -> None:
    rd = _reg_id(result.get("rd"), "rd")
    if rd == 0:
        registers["0"] = 0
        return
    registers[str(rd)] = int(result.get("value", 0)) & 0xFFFFFFFF
    registers["0"] = 0


def compare_registers(
    observed: dict[str, dict[str, int]],
    expected: dict[str, dict[str, int]],
    service_id: str = "regs0",
) -> bool:
    return _normalize_registers(observed.get(service_id, {})) == _normalize_registers(
        expected.get(service_id, {})
    )


def opcode_histogram(program: list[dict[str, Any]]) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for instr in program:
        decoded = decode_testcpu_instruction(instr)
        counter[str(decoded["op"])] += 1
    return dict(sorted(counter.items()))


def _normalize_registers(registers: dict[str, int]) -> dict[str, int]:
    normalized = {str(_reg_id(key, "register")): int(value) for key, value in registers.items()}
    normalized["0"] = 0
    return normalized


def _reg_id(value: Any, name: str) -> int:
    if value is None:
        raise TestCPUReferenceError(f"missing register id: {name}")
    try:
        reg_id = int(value)
    except (TypeError, ValueError) as exc:
        raise TestCPUReferenceError(f"register id {name} must be an integer") from exc
    if reg_id < 0 or reg_id > 31:
        raise TestCPUReferenceError(f"register id {name} out of range 0..31: {reg_id}")
    return reg_id


def _imm(value: Any, name: str) -> int:
    if value is None:
        raise TestCPUReferenceError(f"missing immediate: {name}")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise TestCPUReferenceError(f"immediate {name} must be an integer") from exc
