module testcpu_step(
  input  wire [3:0]  op,
  input  wire [4:0]  rd,
  input  wire [31:0] lhs,
  input  wire [31:0] rhs,
  input  wire [31:0] imm,
  input  wire [31:0] memory_read_data,
  output wire        register_write_enable,
  output wire [31:0] register_write_data,
  output wire        memory_write_enable,
  output wire [31:0] memory_address,
  output wire [31:0] memory_write_data
);
  wire [31:0] alu_result;
  wire alu_write_enable;

  testcpu_alu alu(op, lhs, rhs, imm, alu_result, alu_write_enable);

  assign memory_address = lhs + imm;
  assign memory_write_data = rhs;
  assign memory_write_enable = (op == 4'd9);
  assign register_write_enable = (rd != 0) && (alu_write_enable || op == 4'd8);
  assign register_write_data = (op == 4'd8) ? memory_read_data : alu_result;
endmodule
