module testcpu_alu(
  input wire [3:0] op,
  input wire [31:0] lhs,
  input wire [31:0] rhs,
  input wire [31:0] imm,
  output reg [31:0] result,
  output reg write_enable
);
  always @* begin
    result = 32'b0;
    write_enable = 1'b1;
    case (op)
      4'd1: result = imm;
      4'd2: result = lhs + rhs;
      4'd3: result = lhs + imm;
      4'd4: result = lhs - rhs;
      4'd5: result = lhs & rhs;
      4'd6: result = lhs | rhs;
      4'd7: result = lhs ^ rhs;
      default: write_enable = 1'b0;
    endcase
  end
endmodule
