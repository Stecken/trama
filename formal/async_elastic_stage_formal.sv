module async_elastic_stage_formal;
  (* anyseq *) reg [7:0] next_data;
  (* anyseq *) reg offer_word, release_word, take_word, release_ack;
  reg [2:0] phase = 0;
  reg reset_n = 0;
  reg in_req = 0, out_ack = 0;
  reg [7:0] in_data = 0;
  wire in_ack, out_req;
  wire [7:0] out_data;

  async_elastic_stage #(.WIDTH(8)) dut(reset_n, 1'b1, in_data, in_req, in_ack, out_data, out_req, out_ack, );

  reg previous_input_ack = 0;
  reg queued = 0;
  reg [7:0] expected;
  reg [2:0] delivered = 0;
  wire enqueue = in_ack && !previous_input_ack;
  wire consume = phase == 0 && !out_ack && out_req && take_word;

  // Environment changes happen on phase 0, leaving the remaining microsteps
  // for the event-clock and latch network to converge before checking it.
  always @($global_clock) begin
    phase <= phase + 1'b1;
    if (phase == 7)
      reset_n <= 1'b1;
    previous_input_ack <= in_ack;
    if (reset_n) begin
      if (phase == 0) begin
        if (in_req && in_ack && release_word)
          in_req <= 1'b0;
        if (!in_req && !in_ack && offer_word) begin
          in_data <= next_data;
          in_req <= 1'b1;
        end
        if (out_ack && !out_req && release_ack)
          out_ack <= 1'b0;
        if (consume)
          out_ack <= 1'b1;
      end

      if (enqueue) begin
        assert(!queued);
        queued <= 1'b1;
        expected <= in_data;
      end
      if (consume) begin
        assert(queued);
        assert(out_data == expected);
        queued <= 1'b0;
        if (delivered != 7)
          delivered <= delivered + 1'b1;
      end
      if (phase == 7 && !out_ack) begin
        assert(out_req == queued);
        if (out_req)
          assert(out_data == expected);
      end
      cover(delivered == 3);
      cover(in_req && !in_ack && out_req && queued);
    end
  end
endmodule
