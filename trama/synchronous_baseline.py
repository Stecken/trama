from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import __version__
from .testcpu_reference import execute_testcpu_fixture_state, normalize_testcpu_instruction, parse_testcpu_fixture_state
from .toolchain import runtime_metadata


BASELINE_LIMITATIONS = [
    "generated RTL implements the supported TestCPU arithmetic, memory, and control-flow operations",
    "one architectural instruction per cycle; caches, stalls, and clock gating are not modeled",
    "functional and throughput comparability only; no calibrated area, power, or energy claim",
]


def evaluate_synchronous_baseline(fixture: dict[str, Any], simulation: dict[str, Any] | None, source_file: str, entry: str | None) -> dict[str, Any]:
    reference = execute_testcpu_fixture_state(fixture)
    cycles = int(reference["steps"])
    async_registers = ((simulation or {}).get("final_register_state") or {}).get("regs0")
    async_memory = ((simulation or {}).get("final_service_state") or {}).get("mem0")
    state_match = None if simulation is None else async_registers == reference["registers"] and (async_memory is None or async_memory == reference["memory"])
    return {"version": __version__, "source": source_file, "entry": entry, "kind": "synchronous_single_issue_reference", "instruction_count": cycles, "cycles": cycles, "cycles_per_instruction": 1.0 if cycles else None, "final_register_state": reference["registers"], "final_memory_state": reference["memory"], "reference_final_pc": reference["final_pc"], "async_state_match": state_match, "comparison_scope": "architectural final state only", "limitations": BASELINE_LIMITATIONS, "metadata": runtime_metadata(None, include_tools=False)}


def write_synchronous_baseline_json(path: Path, result: dict[str, Any]) -> None:
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


SYNC_OPCODES = {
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


def emit_synchronous_testcpu_rtl(fixture: dict[str, Any]) -> str:
    program = [normalize_testcpu_instruction(item) for item in fixture.get("instrs", [])]
    pc_width = max(8, len(program).bit_length())
    rom_lines: list[str] = []
    for index, instr in enumerate(program):
        op = str(instr.get("op"))
        if op not in SYNC_OPCODES:
            raise ValueError(f"synchronous RTL baseline does not yet support {op}")
        rs1 = instr.get("rs1", instr.get("base", 0))
        rs2 = instr.get("rs2", instr.get("rs", 0))
        imm = instr.get("imm", instr.get("offset", 0))
        rom_lines.append(
            f"      {pc_width}'d{index}: begin instr_op=4'd{SYNC_OPCODES[op]}; instr_rd=5'd{int(instr.get('rd', 0))}; "
            f"instr_rs1=5'd{int(rs1)}; instr_rs2=5'd{int(rs2)}; "
            f"instr_imm=32'h{int(imm) & 0xFFFFFFFF:08x}; instr_target={pc_width}'d{int(instr.get('target', 0))}; end"
        )
    rom = "\n".join(rom_lines)
    return f"""// Generated synchronous single-issue comparison baseline for TestCPU.
module trama_sync_testcpu(
  input logic clk, input logic reset_n, input logic start,
  output logic done, output logic [31:0] cycle_count,
  output logic [31:0] debug_r1, debug_r2, debug_r3, debug_r4,
  output logic [31:0] debug_r5, debug_r6, debug_r7
);
  logic [31:0] regs [0:31];
  logic [31:0] dmem [0:255];
  logic [3:0] instr_op;
  logic [4:0] instr_rd, instr_rs1, instr_rs2;
  logic [31:0] instr_imm;
  logic [{pc_width - 1}:0] instr_target;
  logic [{pc_width - 1}:0] pc;
  logic running;
  integer i;
  localparam [{pc_width - 1}:0] PROGRAM_LEN = {pc_width}'d{len(program)};
  assign debug_r1=regs[1]; assign debug_r2=regs[2]; assign debug_r3=regs[3];
  assign debug_r4=regs[4]; assign debug_r5=regs[5]; assign debug_r6=regs[6]; assign debug_r7=regs[7];
  always_comb begin
    instr_op=0; instr_rd=0; instr_rs1=0; instr_rs2=0; instr_imm=0; instr_target=0;
    case (pc)
{rom}
      default: begin end
    endcase
  end
  always_ff @(posedge clk) begin
    if (!reset_n) begin
      for (i=0; i<32; i=i+1) regs[i] <= 32'b0;
      pc <= 0; running <= 0; done <= 0; cycle_count <= 0;
    end else if (start && !running) begin
      pc <= 0; running <= 1; done <= 0; cycle_count <= 0;
    end else if (running) begin
      if (pc >= PROGRAM_LEN) begin
        running <= 0; done <= 1;
      end else begin
        cycle_count <= cycle_count + 1;
        regs[0] <= 0;
        case (instr_op)
          4'd1: begin if (instr_rd != 0) regs[instr_rd] <= instr_imm; pc <= pc + 1; end
          4'd2: begin if (instr_rd != 0) regs[instr_rd] <= regs[instr_rs1] + regs[instr_rs2]; pc <= pc + 1; end
          4'd3: begin if (instr_rd != 0) regs[instr_rd] <= regs[instr_rs1] + instr_imm; pc <= pc + 1; end
          4'd4: begin if (instr_rd != 0) regs[instr_rd] <= regs[instr_rs1] - regs[instr_rs2]; pc <= pc + 1; end
          4'd5: begin if (instr_rd != 0) regs[instr_rd] <= regs[instr_rs1] & regs[instr_rs2]; pc <= pc + 1; end
          4'd6: begin if (instr_rd != 0) regs[instr_rd] <= regs[instr_rs1] | regs[instr_rs2]; pc <= pc + 1; end
          4'd7: begin if (instr_rd != 0) regs[instr_rd] <= regs[instr_rs1] ^ regs[instr_rs2]; pc <= pc + 1; end
          4'd8: begin if (instr_rd != 0) regs[instr_rd] <= dmem[(regs[instr_rs1] + instr_imm) >> 2]; pc <= pc + 1; end
          4'd9: begin dmem[(regs[instr_rs1] + instr_imm) >> 2] <= regs[instr_rs2]; pc <= pc + 1; end
          4'd10: pc <= instr_target;
          4'd11: if (regs[instr_rs1] == regs[instr_rs2]) pc <= instr_target; else pc <= pc + 1;
          4'd12: if (regs[instr_rs1] != regs[instr_rs2]) pc <= instr_target; else pc <= pc + 1;
          default: pc <= pc + 1;
        endcase
      end
    end
  end
endmodule
"""


def emit_synchronous_testcpu_tb(fixture: dict[str, Any]) -> str:
    reference = execute_testcpu_fixture_state(fixture)
    _, initial_regs, initial_mem = parse_testcpu_fixture_state(fixture)
    lines = [
        "module tb_trama_sync_testcpu;",
        "logic clk=0, reset_n=0, start=0; logic done; logic [31:0] cycles; logic [31:0] r1,r2,r3,r4,r5,r6,r7;",
        "trama_sync_testcpu dut(clk,reset_n,start,done,cycles,r1,r2,r3,r4,r5,r6,r7);",
        "always #5 clk=~clk;",
        'initial begin $dumpfile("sync_baseline.vcd"); $dumpvars(0,tb_trama_sync_testcpu); repeat(2) @(negedge clk); reset_n=1;',
    ]
    lines.append("for (integer i=0; i<256; i=i+1) dut.dmem[i]=0;")
    for reg, value in sorted(initial_regs.items(), key=lambda item: int(item[0])):
        lines.append(f"dut.regs[{int(reg)}]=32'h{int(value) & 0xFFFFFFFF:08x};")
    for address, value in sorted(initial_mem.items(), key=lambda item: int(item[0])):
        lines.append(f"dut.dmem[{int(address) >> 2}]=32'h{int(value) & 0xFFFFFFFF:08x};")
    lines.append("@(negedge clk); start=1; @(negedge clk); start=0; wait(done); @(negedge clk);")
    for reg, value in reference["registers"].items():
        lines.append(f"if (dut.regs[{int(reg)}] !== 32'h{int(value) & 0xFFFFFFFF:08x}) $fatal(1, \"r{reg}\");")
    for address, value in reference["memory"].items():
        lines.append(f"if (dut.dmem[{int(address) >> 2}] !== 32'h{int(value) & 0xFFFFFFFF:08x}) $fatal(1, \"mem[{address}]\");")
    lines.extend([
        f"if (cycles !== 32'd{int(reference['steps'])}) $fatal(1, \"cycles\");",
        f"if (dut.pc !== {int(reference['final_pc'])}) $fatal(1, \"final PC\");",
        '$display("SYNC_BASELINE_PASS"); $finish; end',
        f'initial begin repeat ({int(reference["steps"]) + 10}) @(posedge clk); $fatal(1, "baseline watchdog expired"); end',
        "endmodule",
        "",
    ])
    return "\n".join(lines)


def emit_synchronous_yosys_script() -> str:
    return """read_verilog -sv sync_baseline.sv
synth -top trama_sync_testcpu
tee -o sync_baseline_stats.txt stat
write_verilog -noattr sync_baseline_synth.v
"""


def emit_synchronous_fpga_wrapper() -> str:
    return """module trama_sync_fpga(
  input wire clk, input wire reset_n, input wire start,
  output wire done, output wire [7:0] checksum
);
  wire [31:0] cycles, r1, r2, r3, r4, r5, r6, r7;
  trama_sync_testcpu core(clk, reset_n, start, done, cycles, r1, r2, r3, r4, r5, r6, r7);
  assign checksum = r1[7:0] ^ r2[7:0] ^ r3[7:0] ^ r4[7:0] ^ r5[7:0] ^ r6[7:0] ^ r7[7:0] ^ cycles[7:0];
endmodule
"""
