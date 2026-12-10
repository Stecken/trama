`timescale 1ns/1ps
module scalar_dataflow_timed_tb;
  reg [7:0] input_word = 8'b0;
  reg input_request = 0, output_ack = 0;
  wire input_ack, output_request;
  wire [15:0] output_word;
  reg [7:0] expected_low, expected_high;
  realtime launched, observed, minimum_delay;
  integer n;

  scalar_dataflow_async dut(
    .c0_ext_data(input_word), .c0_ext_req(input_request), .c0_ext_ack(input_ack),
    .c6_ext_data(output_word), .c6_ext_req(output_request), .c6_ext_ack(output_ack)
  );

  initial begin
    $sdf_annotate("routed.sdf", dut);
    $dumpfile("timed.vcd");
    $dumpvars(1, scalar_dataflow_timed_tb);
    minimum_delay = 100.0;
    #3;
    for (n=0; n<256; n=n+1) begin
      input_word = n;
      expected_low = input_word + 8'd1;
      expected_high = input_word ^ 8'd3;
      #2;
      launched = $realtime;
      input_request = 1;
      if (n == 0) begin
        #3;
        if (output_request !== 0 || input_ack !== 1) $fatal(1, "filter drop");
      end else begin
        @(posedge output_request);
        observed = $realtime - launched;
        if (observed < minimum_delay) minimum_delay = observed;
        if (observed < 1.0) $fatal(1, "unannotated or early request: %0.3f ns", observed);
        if (output_word !== {expected_high, expected_low}) $fatal(1, "data at request for %0d", n);
        if (input_ack !== 0) $fatal(1, "ack before consumer");
        output_ack = 1;
        #3;
        if (input_ack !== 1) $fatal(1, "ack after consumer");
      end
      input_request = 0;
      output_ack = 0;
      #3;
      if (output_request !== 0 || input_ack !== 0) $fatal(1, "return to zero");
    end
    $display("SCALAR_ROUTED_TIMED_PASS inputs=256 minimum_request_ns=%0.3f", minimum_delay);
    $finish;
  end
  initial begin
    #3000;
    $fatal(1, "timed test did not complete");
  end
endmodule
