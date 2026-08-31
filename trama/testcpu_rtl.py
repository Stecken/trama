from __future__ import annotations

from typing import Any

from .testcpu_layout import pack_testcpu_instruction
from .testcpu_reference import execute_testcpu_fixture_state


def emit_testcpu_request_testbench(fixture: dict[str, Any]) -> str:
    reference = execute_testcpu_fixture_state(fixture)
    lines = [
        "module tb_testcpu_request_core;",
        "reg reset_n=0; reg [58:0] instr_data=0; reg instr_req=0; wire instr_ack; wire [31:0] ack_data; wire ack_req; reg ack_ack=1;",
        "testcpu_async dut(.c0_ext_data(instr_data), .c0_ext_req(instr_req), .c0_ext_ack(instr_ack), .c6_ext_data(ack_data), .c6_ext_req(ack_req), .c6_ext_ack(ack_ack), .reset_n(reset_n));",
        'initial begin $dumpfile("testcpu_request.vcd"); $dumpvars(0,tb_testcpu_request_core); #2; reset_n=1;',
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
