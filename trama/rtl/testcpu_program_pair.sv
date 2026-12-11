// Matched programmable implementations for physical comparison. Program
// loading uses the same independent write port in both variants.
module testcpu_program_pair #(parameter REQUEST_EDGE = 0)(
  input wire clk, reset_n, issue_enable,
  input wire [8:0] program_length,
  input wire program_write_clock, program_write_enable,
  input wire [7:0] program_write_address,
  input wire [58:0] program_write_data,
  output wire done,
  output wire [7:0] debug_pc,
  output wire [15:0] debug_flush_count,
  output wire [31:0] debug_r1, debug_r2, debug_r3
);
  reg enabled;
  always @(negedge clk or negedge reset_n) begin
    if (!reset_n) enabled <= 0;
    else enabled <= issue_enable;
  end

  if (REQUEST_EDGE) begin : request_core
    testcpu_program_core core(.reset_n(reset_n), .step_req(clk && enabled),
      .program_length(program_length), .program_write_clock(program_write_clock),
      .program_write_enable(program_write_enable), .program_write_address(program_write_address),
      .program_write_data(program_write_data), .done(done), .debug_pc(debug_pc),
      .debug_flush_count(debug_flush_count), .debug_r1(debug_r1), .debug_r2(debug_r2), .debug_r3(debug_r3));
  end else begin : synchronous_core
    reg [58:0] imem [0:255];
    reg [8:0] pc;
    reg [15:0] redirects;
    wire [58:0] instruction = imem[pc[7:0]];
    wire [31:0] a, b;
    wire [7:0] next_pc;
    wire taken, flush;
    wire execute = enabled && !done;
    assign done = pc >= program_length;
    assign debug_pc = pc[7:0];
    assign debug_flush_count = redirects;

    always @(posedge program_write_clock)
      if (program_write_enable) imem[program_write_address] <= program_write_data;

    testcpu_arch_state state(.reset_n(reset_n), .event_clock(clk), .execute_enable(execute),
      .op(instruction[3:0]), .rd(instruction[8:4]), .rs1(instruction[13:9]), .rs2(instruction[18:14]),
      .imm(instruction[50:19]), .debug_r1(debug_r1), .debug_r2(debug_r2), .debug_r3(debug_r3),
      .register_probe_index(5'b0), .memory_probe_index(8'b0), .register_probe_data(), .memory_probe_data(),
      .register_state_flat(), .rs1_data(a), .rs2_data(b));
    testcpu_control control(instruction[3:0], a, b, pc[7:0], instruction[58:51], next_pc, taken, flush);

    always @(posedge clk or negedge reset_n) begin
      if (!reset_n) begin
        pc <= 0;
        redirects <= 0;
      end else if (execute) begin
        pc <= taken ? {1'b0, next_pc} : pc + 9'd1;
        if (flush) redirects <= redirects + 1'b1;
      end
    end
  end
endmodule
