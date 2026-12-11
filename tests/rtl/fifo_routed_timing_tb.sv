`timescale 1ns/1ps
module fifo_routed_timing_tb;
  reg reset_n = 1, in_req = 0, out_ack = 0;
  reg [31:0] in_data = 0;
  wire in_ack, out_req;
  wire [31:0] out_data;
  integer stall_ns, i, delivered = 0;
  reg holding = 0;
  reg [31:0] held;
  realtime launched [0:255];
  realtime latency;

  async_elastic_buffer dut(.reset_n(reset_n), .in_data(in_data), .in_req(in_req),
    .in_ack(in_ack), .out_data(out_data), .out_req(out_req), .out_ack(out_ack));

  function automatic [31:0] pattern(input integer n);
    pattern = 32'h9e3779b9 * (n + 1);
  endfunction

  task automatic send(input [31:0] word, input integer index);
    begin
      in_data = word;
      #2;
      if (index >= 0) launched[index] = $realtime;
      in_req = 1;
      wait (in_ack === 1'b1); #1; in_req = 0;
      wait (in_ack === 1'b0); #1;
    end
  endtask

  always @(out_data or out_req)
    if (holding && (out_req !== 1'b1 || out_data !== held)) $fatal(1, "offer changed before acknowledge");

  initial begin
    $sdf_annotate("annotated.sdf", dut);
    if (!$value$plusargs("STALL_NS=%d", stall_ns)) $fatal(1, "missing receiver delay");
    #2; reset_n = 0; #5; reset_n = 1; #5;
    fork
      begin
        for (i = 0; i < 256; i = i + 1) send(pattern(i), i);
      end
      begin
        repeat (256) begin
          wait (out_req === 1'b1);
          latency = $realtime - launched[delivered];
          if (out_data !== pattern(delivered) || latency <= 0)
            $fatal(1, "invalid word at request %0d: got %h at %0.3f ns", delivered, out_data, $realtime);
          held = out_data; holding = 1; #(stall_ns); holding = 0;
          if (out_req !== 1'b1 || out_data !== pattern(delivered)) $fatal(1, "offer changed during stall");
          $display("FIFO_LATENCY %0d %0.3f", delivered, latency);
          delivered = delivered + 1;
          out_ack = 1; wait (out_req === 1'b0); #1; out_ack = 0;
        end
      end
    join
    #10;
    if (in_ack !== 0 || out_req !== 0) $fatal(1, "FIFO failed to drain");
    send(32'habcddcba, -1); send(32'hfedccdef, -1);
    if (out_req !== 1 || out_data !== 32'habcddcba) $fatal(1, "FIFO did not hold pre-reset words");
    reset_n = 0; #5; reset_n = 1; #5;
    if (out_req !== 0 || in_ack !== 0) $fatal(1, "FIFO retained an offer after reset");
    send(32'habcdef01, -1);
    wait (out_req === 1'b1);
    if (out_data !== 32'habcdef01) $fatal(1, "first word after reset was corrupted");
    out_ack = 1; wait (out_req === 0); #1; out_ack = 0; #5;
    if (out_req !== 0 || in_ack !== 0) $fatal(1, "spurious transfer after reset");
    $display("FIFO_ROUTED_TIMED_PASS words=%0d stall_ns=%0d", delivered, stall_ns);
    $finish;
  end
  initial begin #20000; $fatal(1, "routed FIFO watchdog expired after %0d outputs", delivered); end
endmodule
