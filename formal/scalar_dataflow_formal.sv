module scalar_dataflow_formal;
  (* anyconst *) reg [7:0] input_word;
  (* anyconst *) reg input_request, output_ack;
  wire input_ack, output_request;
  wire [15:0] output_word;
  wire [7:0] left = input_word + 8'd1;
  wire [7:0] right = input_word ^ 8'd3;
  scalar_dataflow_async dut(input_word, input_request, input_ack,
                            output_word, output_request, output_ack);

  always @* begin
    if (input_word == 0) begin
      assert(!output_request);
      assert(input_ack == input_request);
    end else begin
      assert(output_request == input_request);
      assert(input_ack == output_ack);
      assert(output_word[7:0] == left);
      assert(output_word[15:8] == right);
    end
  end
endmodule
