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
    "Load",
    "Store",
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


def parse_testcpu_fixture_state(
    fixture: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, int]]:
    program, registers = parse_testcpu_fixture(fixture)
    services = fixture.get("services", {})
    if not isinstance(services, dict):
        services = {}
    mem0 = services.get("mem0", {})
    memory = mem0.get("memory", mem0.get("words", {})) if isinstance(mem0, dict) else {}
    if not isinstance(memory, dict):
        raise TestCPUReferenceError("mem0.memory must be a JSON object")
    return program, registers, _normalize_memory(memory)


def execute_testcpu_fixture(fixture: dict[str, Any]) -> dict[str, int]:
    program, initial_registers = parse_testcpu_fixture(fixture)
    return execute_testcpu_reference(program, initial_registers)


def execute_testcpu_fixture_state(fixture: dict[str, Any]) -> dict[str, Any]:
    program, initial_registers, initial_memory = parse_testcpu_fixture_state(fixture)
    return execute_testcpu_reference_state(program, initial_registers, initial_memory)


def execute_testcpu_reference(
    program: list[dict[str, Any]],
    initial_registers: dict[str, int] | None = None,
) -> dict[str, int]:
    return execute_testcpu_reference_state(program, initial_registers or {}, {})["registers"]


def execute_testcpu_reference_state(
    program: list[dict[str, Any]],
    initial_registers: dict[str, int] | None = None,
    initial_memory: dict[str, int] | None = None,
) -> dict[str, Any]:
    registers = _normalize_registers(initial_registers or {})
    memory = _normalize_memory(initial_memory or {})
    trace: list[dict[str, Any]] = []

    for instr in program:
        decoded = decode_testcpu_instruction(instr)
        operands = read_testcpu_operands(decoded, registers)
        result = execute_testcpu_operands(operands, memory)
        write_testcpu_result(registers, result)
        if result.get("op") == "Store":
            address = _address(result.get("address"), "effective address")
            value = int(result.get("store_value", result.get("value", 0))) & 0xFFFFFFFF
            before = int(memory.get(str(address), 0))
            memory[str(address)] = value
            trace.append(
                {
                    "op": "Store",
                    "address": address,
                    "value": value,
                    "state_before": before,
                    "state_after": value,
                }
            )
        elif result.get("op") == "Load":
            address = _address(result.get("address"), "effective address")
            trace.append(
                {
                    "op": "Load",
                    "address": address,
                    "value": int(result.get("value", 0)),
                    "state_before": int(memory.get(str(address), 0)),
                    "state_after": int(memory.get(str(address), 0)),
                }
            )

    registers["0"] = 0
    return {
        "registers": dict(sorted(registers.items(), key=lambda item: int(item[0]))),
        "memory": dict(sorted(memory.items(), key=lambda item: int(item[0]))),
        "memory_trace": trace,
    }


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
    if op == "Load":
        return {
            "op": op,
            "rd": _reg_id(instr.get("rd"), "rd"),
            "base": _reg_id(instr.get("base"), "base"),
            "offset": _imm(instr.get("offset"), "offset"),
        }
    if op == "Store":
        return {
            "op": op,
            "rs": _reg_id(instr.get("rs"), "rs"),
            "base": _reg_id(instr.get("base"), "base"),
            "offset": _imm(instr.get("offset"), "offset"),
            "rd": 0,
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
    if "base" in decoded:
        operands["base_value"] = read_testcpu_register(registers, decoded["base"])
    if "rs" in decoded:
        operands["store_value"] = read_testcpu_register(registers, decoded["rs"])
    return operands


def execute_testcpu_operands(
    operands: dict[str, Any],
    memory: dict[str, int] | None = None,
) -> dict[str, Any]:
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
    elif op == "Load":
        address = _effective_address(operands)
        words = _normalize_memory(memory or {})
        value = int(words.get(str(address), 0))
        return {"op": "Load", "rd": rd, "address": address, "value": value & 0xFFFFFFFF}
    elif op == "Store":
        address = _effective_address(operands)
        store_value = int(operands["store_value"]) & 0xFFFFFFFF
        return {
            "op": "Store",
            "rd": 0,
            "address": address,
            "value": store_value,
            "store_value": store_value,
        }
    else:
        raise TestCPUReferenceError(f"unknown instruction op: {op}")
    return {"op": op, "rd": rd, "value": value & 0xFFFFFFFF}


def read_testcpu_register(registers: dict[str, int], reg_id: int) -> int:
    reg = _reg_id(reg_id, "reg")
    if reg == 0:
        return 0
    return int(registers.get(str(reg), 0))


def write_testcpu_result(registers: dict[str, int], result: dict[str, Any]) -> None:
    if result.get("op") == "Store":
        registers["0"] = 0
        return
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


def compare_memory(
    observed: dict[str, dict[str, int]],
    expected: dict[str, dict[str, int]],
    service_id: str = "mem0",
) -> bool:
    return _normalize_memory(observed.get(service_id, {})) == _normalize_memory(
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


def _normalize_memory(memory: dict[str, int]) -> dict[str, int]:
    normalized: dict[str, int] = {}
    for key, value in memory.items():
        address = _address(key, "address")
        normalized[str(address)] = int(value) & 0xFFFFFFFF
    return normalized


def _effective_address(operands: dict[str, Any]) -> int:
    return _address(int(operands["base_value"]) + int(operands["offset"]), "effective address")


def _address(value: Any, name: str) -> int:
    try:
        address = int(value)
    except (TypeError, ValueError) as exc:
        raise TestCPUReferenceError(f"{name} must be a UInt<32> address") from exc
    if address < 0 or address > 0xFFFFFFFF:
        raise TestCPUReferenceError(f"{name} out of range 0..2^32-1: {address}")
    if address % 4 != 0:
        raise TestCPUReferenceError(f"{name} must be 4-byte aligned: {address}")
    return address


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
