module testcpu_program_core(
  input  wire        reset_n,
  input  wire        step_req,
  input  wire [8:0]  program_length,
  input  wire        program_write_clock,
  input  wire        program_write_enable,
  input  wire [7:0]  program_write_address,
  input  wire [58:0] program_write_data,
  output wire        done,
  output wire [7:0]  debug_pc,
  output wire [15:0] debug_flush_count,
  output wire [31:0] debug_r1,
  output wire [31:0] debug_r2,
  output wire [31:0] debug_r3
);
  reg [58:0] imem [0:255];
  // Keep an architectural end position after the last encodable address.
  // The public debug port keeps its 8-bit layout, with done marking the end.
  reg [8:0] pc;
  reg [15:0] flush_count;
  wire [58:0] instr_data = imem[pc[7:0]];
  wire [3:0] op = instr_data[3:0];
  wire [4:0] rd = instr_data[8:4];
  wire [4:0] rs1 = instr_data[13:9];
  wire [4:0] rs2 = instr_data[18:14];
  wire [31:0] imm = instr_data[50:19];
  wire [7:0] target = instr_data[58:51];
  wire [31:0] unused_register_probe, unused_memory_probe;
  wire [1023:0] unused_register_state;
  wire [31:0] rs1_data, rs2_data;
  wire [7:0] next_pc;
  wire branch_taken, flush;

  testcpu_arch_state state(
    reset_n, step_req, !done, op, rd, rs1, rs2, imm,
    debug_r1, debug_r2, debug_r3,
    5'b0, 8'b0, unused_register_probe, unused_memory_probe,
    unused_register_state, rs1_data, rs2_data
  );
  testcpu_control control(
    op, rs1_data, rs2_data, pc[7:0], target, next_pc, branch_taken, flush
  );

  assign done = pc >= program_length;
  assign debug_pc = pc[7:0];
  assign debug_flush_count = flush_count;

  always @(posedge program_write_clock) begin
    if (program_write_enable) imem[program_write_address] <= program_write_data;
  end

  always @(posedge step_req or negedge reset_n) begin
    if (!reset_n) begin
      pc <= 9'b0;
      flush_count <= 16'b0;
    end else if (!done) begin
      pc <= branch_taken ? {1'b0, next_pc} : pc + 9'd1;
      if (flush) flush_count <= flush_count + 1'b1;
    end
  end
endmodule
