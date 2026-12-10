module testcpu_request_core(
  input  wire        reset_n,
  input  wire [58:0] instr_data,
  input  wire        instr_req,
  output wire        instr_ack,
  output wire [31:0] ack_data,
  output wire        ack_req,
  input  wire        ack_ack,
  output wire [31:0] debug_r1,
  output wire [31:0] debug_r2,
  output wire [31:0] debug_r3
);
  wire [3:0] op = instr_data[3:0];
  wire [4:0] rd = instr_data[8:4];
  wire [4:0] rs1 = instr_data[13:9];
  wire [4:0] rs2 = instr_data[18:14];
  wire [31:0] imm = instr_data[50:19];
  wire [31:0] unused_register_probe;
  wire [31:0] unused_memory_probe;
  wire [1023:0] unused_register_state;
  wire [31:0] unused_rs1_data;
  wire [31:0] unused_rs2_data;
  testcpu_arch_state state(
    reset_n, instr_req, 1'b1, op, rd, rs1, rs2, imm,
    debug_r1, debug_r2, debug_r3,
    5'b0, 8'b0, unused_register_probe, unused_memory_probe, unused_register_state,
    unused_rs1_data, unused_rs2_data
  );
  testcpu_request_handshake handshake(
    instr_req, ack_ack, instr_ack, ack_data, ack_req
  );
endmodule
