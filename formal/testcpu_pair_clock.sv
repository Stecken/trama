// One solver step per half-cycle. Issue, reset and loader inputs may change
// at either boundary. The functional harness samples at the RTL clock edges.
module testcpu_pair_clock(
  input wire reset_n, issue_enable, program_write_enable,
  input wire [8:0] program_length,
  input wire [7:0] program_write_address, observed_data_word, observed_instruction,
  input wire [58:0] program_write_data
);
  reg step_clk = 0;
  always @($global_clock) step_clk <= !step_clk;
`ifdef TRAMA_GATED_PAIR
  // The gated-clock interface requires reset to settle before a rising
  // source edge. A reset change coincident with issue has no ordered edge.
  reg sampled_reset_n = 0;
  always @(negedge step_clk) sampled_reset_n <= reset_n;
  testcpu_program_formal check_core(.reset_n(sampled_reset_n), .*);
`else
  testcpu_program_formal check_core(.*);
`endif
endmodule
