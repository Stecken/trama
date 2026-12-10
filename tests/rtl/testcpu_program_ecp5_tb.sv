`timescale 1ns/1ps
module testcpu_program_ecp5_tb;
  localparam [8:0] PROGRAM_LENGTH = 10;
  reg reset_n = 1, step_req = 0, write_clock = 0, write_enable = 0;
  reg [7:0] write_address = 0;
  reg [58:0] write_data = 0;
  reg [58:0] instructions[0:PROGRAM_LENGTH-1];
  wire rtl_done, gate_done;
  wire [7:0] rtl_pc, gate_pc;
  wire [15:0] rtl_redirects, gate_redirects;
  wire [31:0] rtl_r1, rtl_r2, rtl_r3, gate_r1, gate_r2, gate_r3;
  integer i, steps;

  testcpu_program_core rtl(
    .reset_n(reset_n), .step_req(step_req), .program_length(PROGRAM_LENGTH),
    .program_write_clock(write_clock), .program_write_enable(write_enable),
    .program_write_address(write_address), .program_write_data(write_data),
    .done(rtl_done), .debug_pc(rtl_pc), .debug_flush_count(rtl_redirects),
    .debug_r1(rtl_r1), .debug_r2(rtl_r2), .debug_r3(rtl_r3)
  );
  testcpu_program_ecp5_gate gate(
    .reset_n(reset_n), .step_req(step_req), .program_length(PROGRAM_LENGTH),
    .program_write_clock(write_clock), .program_write_enable(write_enable),
    .program_write_address(write_address), .program_write_data(write_data),
    .done(gate_done), .debug_pc(gate_pc), .debug_flush_count(gate_redirects),
    .debug_r1(gate_r1), .debug_r2(gate_r2), .debug_r3(gate_r3)
  );

  task check_outputs;
    begin
      if ((^{rtl_done, rtl_pc, rtl_redirects, rtl_r1, rtl_r2, rtl_r3}) === 1'bx)
        $fatal(1, "program-driven RTL outputs are unknown");
      if ({rtl_done, rtl_pc, rtl_redirects, rtl_r1, rtl_r2, rtl_r3} !==
          {gate_done, gate_pc, gate_redirects, gate_r1, gate_r2, gate_r3})
        $fatal(1, "ECP5 mapped netlist differs from RTL at PC %d", rtl_pc);
    end
  endtask

  initial begin
    $readmemh("mixed.hex", instructions);
    $dumpfile("gate_equivalence.vcd");
    $dumpvars(1, testcpu_program_ecp5_tb);
    #1; reset_n = 0; write_enable = 1;
    for (i = 0; i < PROGRAM_LENGTH; i = i + 1) begin
      write_address = i;
      write_data = instructions[i];
      #42; write_clock = 1;
      #42; write_clock = 0;
    end
    write_enable = 0;
    reset_n = 1;
    #42; check_outputs;
    steps = 0;
    while (!rtl_done && steps < 16) begin
      step_req = 1;
      #42; check_outputs;
      step_req = 0;
      #42; steps = steps + 1;
    end
    if (!rtl_done || rtl_pc != 10 || rtl_redirects != 2 || rtl_r1 != 7 || rtl_r2 != 8 || steps != 7)
      $fatal(1, "mixed-program outputs differ from the fixture");
    $display("TESTCPU_ECP5_GATE_EQUIVALENCE_PASS steps=%0d", steps);
    $finish;
  end
endmodule
