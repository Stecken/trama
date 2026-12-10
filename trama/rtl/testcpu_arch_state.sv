module testcpu_arch_state(
  input  wire        reset_n,
  input  wire        event_clock,
  input  wire        execute_enable,
  input  wire [3:0]  op,
  input  wire [4:0]  rd,
  input  wire [4:0]  rs1,
  input  wire [4:0]  rs2,
  input  wire [31:0] imm,
  output wire [31:0] debug_r1,
  output wire [31:0] debug_r2,
  output wire [31:0] debug_r3,
  input  wire [4:0]  register_probe_index,
  input  wire [7:0]  memory_probe_index,
  output wire [31:0] register_probe_data,
  output wire [31:0] memory_probe_data,
  output wire [1023:0] register_state_flat,
  output wire [31:0] rs1_data,
  output wire [31:0] rs2_data
);
  reg [31:0] regs [0:31];
  wire [31:0] address = regs[rs1] + imm;
  wire [31:0] memory_read_data;
  wire register_write_enable;
  wire [31:0] register_write_data;
  wire memory_write_enable;
  wire [31:0] memory_address;
  wire [31:0] memory_write_data;
  integer i;
  genvar state_index;

  testcpu_step step(
    op, rd, regs[rs1], regs[rs2], imm, memory_read_data,
    register_write_enable, register_write_data,
    memory_write_enable, memory_address, memory_write_data
  );
  testcpu_memory memory(
    event_clock, reset_n && execute_enable && memory_write_enable,
    memory_address[9:2], memory_write_data,
    address[9:2], memory_read_data, memory_probe_index, memory_probe_data
  );

  assign debug_r1 = regs[1];
  assign debug_r2 = regs[2];
  assign debug_r3 = regs[3];
  assign register_probe_data = regs[register_probe_index];
  assign rs1_data = regs[rs1];
  assign rs2_data = regs[rs2];
  generate
    for (state_index=0; state_index<32; state_index=state_index+1) begin: flatten_registers
      assign register_state_flat[state_index*32 +: 32] = regs[state_index];
    end
  endgenerate

  always @(posedge event_clock or negedge reset_n) begin
    if (!reset_n) begin
      for (i=0; i<32; i=i+1) regs[i] <= 32'b0;
    end else if (execute_enable) begin
      if (register_write_enable) regs[rd] <= register_write_data;
      regs[0] <= 32'b0;
    end
  end
endmodule
