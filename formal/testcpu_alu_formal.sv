module testcpu_alu_formal;
  (* anyconst *) reg [3:0] op;
  (* anyconst *) reg [31:0] lhs, rhs, imm;
  wire [31:0] result;
  wire write_enable;
  testcpu_alu dut(op, lhs, rhs, imm, result, write_enable);
  always @* begin
    if (op == 1) begin assert(write_enable); assert(result == imm); end
    if (op == 2) begin assert(write_enable); assert(result == lhs + rhs); end
    if (op == 3) begin assert(write_enable); assert(result == lhs + imm); end
    if (op == 4) begin assert(write_enable); assert(result == lhs - rhs); end
    if (op == 5) begin assert(write_enable); assert(result == (lhs & rhs)); end
    if (op == 6) begin assert(write_enable); assert(result == (lhs | rhs)); end
    if (op == 7) begin assert(write_enable); assert(result == (lhs ^ rhs)); end
    if (op == 0 || op >= 8) assert(!write_enable);
  end
endmodule
