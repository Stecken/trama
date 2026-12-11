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
  testcpu_program_formal check_core(.*);
endmodule
