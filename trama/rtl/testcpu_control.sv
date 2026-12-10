module testcpu_control(
  input  wire [3:0] op,
  input  wire [31:0] lhs,
  input  wire [31:0] rhs,
  input  wire [7:0] current_pc,
  input  wire [7:0] target,
  output reg  [7:0] next_pc,
  output reg        branch_taken,
  output wire       flush
);
  always @* begin
    next_pc = current_pc + 1'b1;
    branch_taken = 1'b0;
    case (op)
      4'd10: branch_taken = 1'b1;
      4'd11: branch_taken = (lhs == rhs);
      4'd12: branch_taken = (lhs != rhs);
      default: branch_taken = 1'b0;
    endcase
    if (branch_taken) next_pc = target;
  end
  wire [8:0] architectural_fallthrough = {1'b0, current_pc} + 9'd1;
  assign flush = branch_taken && ({1'b0, target} != architectural_fallthrough);
endmodule
