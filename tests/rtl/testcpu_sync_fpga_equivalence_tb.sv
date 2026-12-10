`timescale 1ns/1ps
module testcpu_sync_fpga_equivalence_tb;
  reg clk = 0, reset_n = 0, start = 0;
  wire rtl_done, gate_done, routed_done;
  wire [7:0] rtl_checksum, gate_checksum, routed_checksum;
  integer cycles;

  trama_sync_fpga rtl(clk, reset_n, start, rtl_done, rtl_checksum);
  trama_sync_fpga_gate gate(clk, reset_n, start, gate_done, gate_checksum);
  trama_sync_fpga_routed routed(
    .clk(clk), .reset_n(reset_n), .start(start),
    .done(routed_done), .checksum(routed_checksum)
  );

  always #41.667 clk = ~clk;

  task check_outputs;
    begin
      if ((^{rtl_done, rtl_checksum}) === 1'bx)
        $fatal(1, "synchronous RTL reference outputs are unknown");
      if ({gate_done, gate_checksum} !== {rtl_done, rtl_checksum})
        $fatal(1, "mapped FPGA outputs differ from RTL");
      if ({routed_done, routed_checksum} !== {rtl_done, rtl_checksum})
        $fatal(1, "routed FPGA outputs differ from RTL");
    end
  endtask

  initial begin
    $dumpfile("sync_baseline_fpga_equivalence.vcd");
    $dumpvars(1, testcpu_sync_fpga_equivalence_tb);
    repeat (2) begin
      @(negedge clk);
      check_outputs;
    end
    reset_n = 1;
    start = 1;
    @(negedge clk);
    check_outputs;
    start = 0;
    cycles = 0;
    while (!rtl_done && cycles < 256) begin
      @(negedge clk);
      check_outputs;
      cycles = cycles + 1;
    end
    if (!rtl_done)
      $fatal(1, "FPGA fixture did not terminate");
    $display("SYNC_BASELINE_FPGA_EQUIVALENCE_PASS cycles=%0d", cycles);
    $finish;
  end
endmodule
