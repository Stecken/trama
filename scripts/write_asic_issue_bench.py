#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trama.testcpu_layout import pack_testcpu_instruction
from trama.testcpu_reference import execute_testcpu_reference_state, parse_testcpu_fixture_state


def emit_bench(fixture: dict, pattern: str) -> str:
    program, registers, memory = parse_testcpu_fixture_state(fixture)
    initial_registers = registers.copy()
    initial_memory = memory.copy()
    instructions = []
    for _ in range(16):
        result = execute_testcpu_reference_state(program, registers, memory, max_steps=fixture.get("max_steps"))
        instructions.extend(result["executed_instructions"])
        registers, memory = result["registers"], result["memory"]
    setup = []
    for address, value in initial_memory.items():
        setup.extend([
            {"op": "MovImm", "rd": 31, "imm": value},
            {"op": "Store", "rs": 31, "base": 0, "offset": int(address)},
        ])
    setup.append({"op": "MovImm", "rd": 31, "imm": 0})
    setup.extend({"op": "MovImm", "rd": int(reg), "imm": value} for reg, value in initial_registers.items() if reg != "0")
    idle_cycles = 0
    lines = [
        "`timescale 1ns/1ps",
        "module tb_asic_issue;",
        "  reg clk=0, reset_n=1, issue_enable=0;",
        "  reg [58:0] instr_data=0; reg [4:0] register_probe_index=0; reg [7:0] memory_probe_index=0;",
        "  wire [31:0] register_probe_data, memory_probe_data;",
        "  testcpu_asic_issue dut(.clk(clk), .reset_n(reset_n), .issue_enable(issue_enable), .instr_data(instr_data),",
        "      .register_probe_index(register_probe_index), .memory_probe_index(memory_probe_index),",
        "      .register_probe_data(register_probe_data), .memory_probe_data(memory_probe_data));",
        "  always #25 clk=~clk;",
        "  task cycle(input bit enable, input [58:0] word);",
        "    begin issue_enable=enable; instr_data=word; @(posedge clk); #1; end",
        "  endtask",
        "  integer entry;",
        "  initial begin",
        "    #1; reset_n=0; repeat (2) @(posedge clk); #1; reset_n=1;",
        "    for (entry=0; entry<256; entry=entry+1)",
        "      cycle(1, (59'd4 * entry << 19) | 59'd9);",
    ]
    lines.extend(f"    cycle(1, 59'h{pack_testcpu_instruction(instr):015x});" for instr in setup)
    lines.extend(["    cycle(0, 0);", '    $dumpfile("activity.vcd"); $dumpvars(0, dut);'])
    for index, instruction in enumerate(instructions):
        gap = 7 if pattern == "sparse" else 12 if pattern == "burst" and index and index % 4 == 0 else 0
        if gap:
            lines.append(f"    repeat ({gap}) cycle(0, 0);")
            idle_cycles += gap
        lines.append(f"    cycle(1, 59'h{pack_testcpu_instruction(instruction):015x});")
    lines.extend(["    $dumpoff;", "    issue_enable=0;"])
    for reg in range(32):
        expected = registers.get(str(reg), 0)
        lines.append(f"    register_probe_index=5'd{reg}; #2; if (register_probe_data !== 32'd{expected}) $fatal(1, \"r{reg}\");")
    for address, expected in memory.items():
        lines.append(f"    memory_probe_index=8'd{int(address) >> 2}; #2; if (memory_probe_data !== 32'd{expected}) $fatal(1, \"mem[{address}]\");")
    lines.extend([
        f'    $display("ASIC_ISSUE_PASS retired={len(instructions)} cycles={len(instructions) + idle_cycles} period_ns=50");',
        "    $finish;",
        "  end",
        "endmodule",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate matched gate-level workload stimulus")
    parser.add_argument("fixture", type=Path)
    parser.add_argument("pattern", choices=("dense", "sparse", "burst"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(emit_bench(json.loads(args.fixture.read_text(encoding="utf-8")), args.pattern), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
