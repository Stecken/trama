from __future__ import annotations

from typing import Any

from .testcpu_layout import pack_testcpu_instruction
from .testcpu_reference import execute_testcpu_fixture_state


def emit_testcpu_request_testbench(fixture: dict[str, Any]) -> str:
    reference = execute_testcpu_fixture_state(fixture)
    lines = [
        "module tb_testcpu_request_core;",
        "reg reset_n=1; reg [58:0] instr_data=0; reg instr_req=0; wire instr_ack; wire [31:0] ack_data; wire ack_req; reg ack_ack=1;",
        "testcpu_async dut(.c0_ext_data(instr_data), .c0_ext_req(instr_req), .c0_ext_ack(instr_ack), .c6_ext_data(ack_data), .c6_ext_req(ack_req), .c6_ext_ack(ack_ack), .reset_n(reset_n));",
        'initial begin $dumpfile("testcpu_request.vcd"); $dumpvars(0,tb_testcpu_request_core); reset_n=0; #2; reset_n=1;',
    ]
    services = fixture.get("services", {})
    initial_regs = ((services.get("regs0") or {}).get("registers") or {})
    initial_mem = ((services.get("mem0") or {}).get("memory", (services.get("mem0") or {}).get("words", {})) or {})
    for reg, value in sorted(initial_regs.items(), key=lambda item: int(item[0])):
        lines.append(f"dut.testcpu_request_core_inst.state.regs[{int(reg)}]=32'h{int(value) & 0xFFFFFFFF:08x};")
    for address, value in sorted(initial_mem.items(), key=lambda item: int(item[0])):
        lines.append(f"dut.testcpu_request_core_inst.state.memory.words[{int(address) >> 2}]=32'h{int(value) & 0xFFFFFFFF:08x};")
    for instruction in reference["executed_instructions"]:
        packed = pack_testcpu_instruction(instruction)
        lines.append(f"instr_data=59'h{packed:015x}; #1; instr_req=1; #1; if (!ack_req || ack_data !== 32'd1 || !instr_ack) $fatal(1, \"handshake\"); instr_req=0; #1;")
    for reg, value in reference["registers"].items():
        lines.append(f"if (dut.testcpu_request_core_inst.state.regs[{int(reg)}] !== 32'h{int(value) & 0xFFFFFFFF:08x}) $fatal(1, \"r{reg}\");")
    for address, value in reference["memory"].items():
        lines.append(f"if (dut.testcpu_request_core_inst.state.memory.words[{int(address) >> 2}] !== 32'h{int(value) & 0xFFFFFFFF:08x}) $fatal(1, \"mem[{address}]\");")
    lines.extend(
        [
            '$display("TESTCPU_REQUEST_RTL_PASS instructions=%0d registers=%0d memory=%0d", '
            f"{len(reference['executed_instructions'])}, {len(reference['registers'])}, {len(reference['memory'])}); $finish; end",
            "endmodule",
            "",
        ]
    )
    return "\n".join(lines)


def emit_testcpu_program_testbench(fixture: dict[str, Any]) -> str:
    reference = execute_testcpu_fixture_state(fixture)
    program = fixture.get("instrs", [])
    lines = [
        "module tb_testcpu_program_core;",
        f"reg reset_n=1; reg step_req=0; wire done; wire [7:0] debug_pc; wire [15:0] debug_flush_count; wire [31:0] debug_r1,debug_r2,debug_r3; localparam [8:0] PROGRAM_LENGTH={len(program)};",
        "reg [7:0] retired_pc, store_word; reg [3:0] retired_op; reg [4:0] retired_rd; reg reg_write, mem_write;",
        "testcpu_program_core dut(reset_n,step_req,PROGRAM_LENGTH,1'b0,1'b0,8'b0,59'b0,done,debug_pc,debug_flush_count,debug_r1,debug_r2,debug_r3);",
        'initial begin $dumpfile("testcpu_program.vcd"); $dumpvars(0,tb_testcpu_program_core); reset_n=0; #2; reset_n=1;',
    ]
    for pc, instruction in enumerate(program):
        lines.append(f"dut.imem[{pc}]=59'h{pack_testcpu_instruction(instruction):015x};")
    services = fixture.get("services", {})
    initial_regs = ((services.get("regs0") or {}).get("registers") or {})
    initial_mem = ((services.get("mem0") or {}).get("memory", (services.get("mem0") or {}).get("words", {})) or {})
    for reg, value in sorted(initial_regs.items(), key=lambda item: int(item[0])):
        lines.append(f"dut.state.regs[{int(reg)}]=32'h{int(value) & 0xFFFFFFFF:08x};")
    for address, value in sorted(initial_mem.items(), key=lambda item: int(item[0])):
        lines.append(f"dut.state.memory.words[{int(address) >> 2}]=32'h{int(value) & 0xFFFFFFFF:08x};")
    lines.extend([
        f"repeat ({int(reference['steps'])}) begin",
        '  #1; if (done) $fatal(1, "program halted early");',
        "  retired_pc=debug_pc; retired_op=dut.op; retired_rd=dut.rd;",
        "  reg_write=dut.state.register_write_enable; mem_write=dut.state.memory_write_enable;",
        "  store_word=dut.state.memory_address[9:2]; step_req=1; #1;",
        '  $display("TESTCPU_PROGRAM_STEP pc=%0d op=%0d next_pc=%0d redirects=%0d rw=%0d rd=%0d rv=%0d mw=%0d addr=%0d mv=%0d",',
        "    retired_pc, retired_op, dut.pc, debug_flush_count, reg_write, retired_rd,",
        "    reg_write ? dut.state.regs[retired_rd] : 32'd0, mem_write, {store_word, 2'b0},",
        "    mem_write ? dut.state.memory.words[store_word] : 32'd0);",
        "  step_req=0; #1;",
        "end",
    ])
    lines.append("if (!done) $fatal(1, \"program did not terminate\");")
    lines.append(f"if (dut.pc !== 9'd{int(reference['final_pc'])}) $fatal(1, \"pc expected={int(reference['final_pc'])} actual=%0d\", dut.pc);")
    for reg, value in reference["registers"].items():
        lines.append(f"if (dut.state.regs[{int(reg)}] !== 32'h{int(value) & 0xFFFFFFFF:08x}) $fatal(1, \"r{reg}\");")
    for address, value in reference["memory"].items():
        lines.append(f"if (dut.state.memory.words[{int(address) >> 2}] !== 32'h{int(value) & 0xFFFFFFFF:08x}) $fatal(1, \"mem[{address}]\");")
    lines.extend(
        [
            '$display("TESTCPU_PROGRAM_RTL_PASS instructions=%0d final_pc=%0d flushes=%0d", '
            f"{int(reference['steps'])}, dut.pc, debug_flush_count); $finish; end",
            "endmodule",
            "",
        ]
    )
    return "\n".join(lines)
