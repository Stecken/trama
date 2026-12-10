module testcpu_control_formal;
  (* anyconst *) reg [3:0] op;
  (* anyconst *) reg [31:0] lhs, rhs;
  (* anyconst *) reg [7:0] current_pc, target;
  wire [7:0] next_pc;
  wire branch_taken, flush;

  testcpu_control dut(op, lhs, rhs, current_pc, target, next_pc, branch_taken, flush);

  always @* begin
    if (op == 10) assert(branch_taken);
    if (op == 11) assert(branch_taken == (lhs == rhs));
    if (op == 12) assert(branch_taken == (lhs != rhs));
    if (op < 10 || op > 12) assert(!branch_taken);
    if (branch_taken) assert(next_pc == target);
    else assert(next_pc == current_pc + 1'b1);
    assert(flush == (branch_taken && {1'b0, target} != {1'b0, current_pc} + 9'd1));
  end
endmodule
