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
  reg [31:0] regs [0:31];
  reg [31:0] dmem [0:255];
  wire register_write_enable;
  wire [31:0] register_write_data;
  wire memory_write_enable;
  wire [31:0] memory_address;
  wire [31:0] memory_write_data;
  integer i;

  testcpu_step step(
    op, rd, regs[rs1], regs[rs2], imm, dmem[(regs[rs1] + imm) >> 2],
    register_write_enable, register_write_data,
    memory_write_enable, memory_address, memory_write_data
  );
  testcpu_request_handshake handshake(
    instr_req, ack_ack, instr_ack, ack_data, ack_req
  );

  assign debug_r1 = regs[1];
  assign debug_r2 = regs[2];
  assign debug_r3 = regs[3];

  // The request transition is the local event clock in this prototype.
  // Delay-robust completion detection and reset release remain physical-backend work.
  always @(posedge instr_req or negedge reset_n) begin
    if (!reset_n) begin
      for (i=0; i<32; i=i+1) regs[i] <= 32'b0;
    end else begin
      if (register_write_enable) regs[rd] <= register_write_data;
      if (memory_write_enable) dmem[memory_address >> 2] <= memory_write_data;
      regs[0] <= 32'b0;
    end
  end
endmodule
