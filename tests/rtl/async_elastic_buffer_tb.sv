`timescale 1ns/1ps
module async_elastic_buffer_tb;
  reg reset_n = 1, in_req = 0, out_ack = 0;
  reg [7:0] in_data = 0;
  wire in_ack, out_req;
  wire [7:0] out_data;
  integer delivered = 0;
  reg consumer_ready = 0;

  async_elastic_buffer #(.WIDTH(8), .DEPTH(3)) dut(
    reset_n, in_data, in_req, in_ack, out_data, out_req, out_ack
  );

  task send(input [7:0] value);
    begin
      in_data = value; #2; in_req = 1;
      wait (in_ack === 1'b1); #2; in_req = 0;
      wait (in_ack === 1'b0); #2;
    end
  endtask

  always begin
    wait (consumer_ready && out_req === 1'b1); #4;
    if (out_data !== 8'(17 + delivered))
      $fatal(1, "out of order position %0d: %0d", delivered, out_data);
    delivered = delivered + 1;
    out_ack = 1;
    wait (out_req === 1'b0); #5; out_ack = 0;
  end

  initial begin
    #1; reset_n = 0; #3; reset_n = 1; #2;
    send(17); send(18); send(19);
    if (!out_req || out_data !== 8'd17) $fatal(1, "first word was not retained");
    fork
      begin
        send(20); send(21); send(22);
      end
      begin
        wait (in_req === 1'b1); #5;
        if (in_ack !== 1'b0) $fatal(1, "accepted more than three words while blocked");
        if (!out_req || out_data !== 8'd17) $fatal(1, "blocked output changed");
        consumer_ready = 1;
      end
    join
    wait (delivered == 6); #20;
    if (out_req !== 1'b0) $fatal(1, "unexpected remaining output");
    consumer_ready = 0;
    send(99); send(100);
    reset_n = 0; #3; reset_n = 1; #2;
    if (out_req !== 1'b0 || in_ack !== 1'b0) $fatal(1, "reset retained a pending word");
    consumer_ready = 1;
    send(23);
    wait (delivered == 7); #20;
    $display("TRAMA_ELASTIC_BUFFER_PASS depth=3 delivered=%0d", delivered);
    $finish;
  end

  initial begin #1000; $fatal(1, "buffer watchdog expired"); end
endmodule
