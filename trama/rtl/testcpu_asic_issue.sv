module testcpu_asic_issue #(
  parameter REQUEST_EDGE = 0
)(
  input  wire        clk,
  input  wire        reset_n,
  input  wire        issue_enable,
  input  wire [58:0] instr_data,
  input  wire [4:0]  register_probe_index,
  input  wire [7:0]  memory_probe_index,
  output wire [31:0] register_probe_data,
  output wire [31:0] memory_probe_data
);
  reg enabled;
  wire event_clock = REQUEST_EDGE ? (clk & enabled) : clk;
  wire writes_enabled = REQUEST_EDGE ? 1'b1 : enabled;

  // Both variants sample exactly the same issue decision. While clk is
  // high, enabling or disabling an issue cannot introduce a request edge.
  always @(negedge clk or negedge reset_n) begin
    if (!reset_n) enabled <= 1'b0;
    else enabled <= issue_enable;
  end

  testcpu_arch_state state(
    .reset_n(reset_n), .event_clock(event_clock), .execute_enable(writes_enabled),
    .op(instr_data[3:0]), .rd(instr_data[8:4]), .rs1(instr_data[13:9]),
    .rs2(instr_data[18:14]), .imm(instr_data[50:19]),
    .debug_r1(), .debug_r2(), .debug_r3(),
    .register_probe_index(register_probe_index), .memory_probe_index(memory_probe_index),
    .register_probe_data(register_probe_data), .memory_probe_data(memory_probe_data),
    .register_state_flat(), .rs1_data(), .rs2_data()
  );
endmodule
