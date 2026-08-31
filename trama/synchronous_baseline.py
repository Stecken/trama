from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import __version__
from .testcpu_reference import execute_testcpu_fixture_state, normalize_testcpu_instruction
from .toolchain import runtime_metadata


BASELINE_LIMITATIONS = [
    "generated arithmetic RTL accompanies this executable reference; memory/control extensions remain pending",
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


SYNC_OPCODES = {"Nop": 0, "MovImm": 1, "Add": 2, "AddImm": 3, "Sub": 4, "And": 5, "Or": 6, "Xor": 7}


def emit_synchronous_testcpu_rtl() -> str:
    return """// Generated synchronous comparison baseline for TestCPU arithmetic.
module trama_sync_testcpu(
  input logic clk, input logic reset_n, input logic instr_valid,
  input logic [3:0] op, input logic [4:0] rd, rs1, rs2,
  input logic [31:0] imm, output logic instr_ready, output logic ack_valid,
  output logic [31:0] debug_r1, debug_r2, debug_r3, debug_r4,
  output logic [31:0] debug_r5, debug_r6, debug_r7
);
  logic [31:0] regs [0:31];
  integer i;
  assign instr_ready = 1'b1;
  assign debug_r1=regs[1]; assign debug_r2=regs[2]; assign debug_r3=regs[3];
  assign debug_r4=regs[4]; assign debug_r5=regs[5]; assign debug_r6=regs[6]; assign debug_r7=regs[7];
  always_ff @(posedge clk) begin
    if (!reset_n) begin
      for (i=0; i<32; i=i+1) regs[i] <= 32'b0;
      ack_valid <= 1'b0;
    end else begin
      ack_valid <= instr_valid;
      if (instr_valid && rd != 0) begin
        case (op)
          4'd1: regs[rd] <= imm;
          4'd2: regs[rd] <= regs[rs1] + regs[rs2];
          4'd3: regs[rd] <= regs[rs1] + imm;
          4'd4: regs[rd] <= regs[rs1] - regs[rs2];
          4'd5: regs[rd] <= regs[rs1] & regs[rs2];
          4'd6: regs[rd] <= regs[rs1] | regs[rs2];
          4'd7: regs[rd] <= regs[rs1] ^ regs[rs2];
          default: regs[rd] <= regs[rd];
        endcase
      end
      regs[0] <= 32'b0;
    end
  end
endmodule
"""


def emit_synchronous_testcpu_tb(fixture: dict[str, Any]) -> str:
    reference = execute_testcpu_fixture_state(fixture)
    program = [normalize_testcpu_instruction(item) for item in fixture.get("instrs", [])]
    lines = ["module tb_trama_sync_testcpu;", "logic clk=0, reset_n=0, instr_valid; logic [3:0] op; logic [4:0] rd,rs1,rs2; logic [31:0] imm; logic ready,ack; logic [31:0] r1,r2,r3,r4,r5,r6,r7;", "trama_sync_testcpu dut(clk,reset_n,instr_valid,op,rd,rs1,rs2,imm,ready,ack,r1,r2,r3,r4,r5,r6,r7);", "always #5 clk=~clk;", "task send(input [3:0] t_op,input [4:0] t_rd,input [4:0] t_rs1,input [4:0] t_rs2,input [31:0] t_imm); begin @(negedge clk); op=t_op;rd=t_rd;rs1=t_rs1;rs2=t_rs2;imm=t_imm;instr_valid=1; @(negedge clk); instr_valid=0; end endtask", 'initial begin $dumpfile("sync_baseline.vcd"); $dumpvars(0,tb_trama_sync_testcpu); instr_valid=0;op=0;rd=0;rs1=0;rs2=0;imm=0; repeat(2) @(negedge clk); reset_n=1;']
    for instr in program:
        op = str(instr.get("op"))
        if op not in SYNC_OPCODES:
            raise ValueError(f"synchronous RTL baseline does not yet support {op}")
        lines.append(f"send(4'd{SYNC_OPCODES[op]},5'd{int(instr.get('rd', 0))},5'd{int(instr.get('rs1', 0))},5'd{int(instr.get('rs2', 0))},32'd{int(instr.get('imm', 0)) & 0xFFFFFFFF});")
    checks = " ".join(f"if (r{idx} !== 32'd{int(reference['registers'].get(str(idx), 0)) & 0xFFFFFFFF}) $fatal(1, \"r{idx}\");" for idx in range(1, 8))
    lines.extend(["@(negedge clk);", checks, '$display("SYNC_BASELINE_PASS"); $finish; end', "endmodule", ""])
    return "\n".join(lines)


def emit_synchronous_yosys_script() -> str:
    return """read_verilog -sv sync_baseline.sv
synth -top trama_sync_testcpu
tee -o sync_baseline_stats.txt stat
write_verilog -noattr sync_baseline_synth.v
"""
