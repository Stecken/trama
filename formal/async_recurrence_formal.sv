module async_recurrence_formal #(parameter LIMIT = 0, GROUP_SIZE = 0);
  // Cut the combinational update at its result. Each new request can
  // supply either value for the watched bit of that result and input.
  (* anyseq *) reg next_raw, next_result, offer, release_in, take, release_out;
  reg [2:0] phase = 0;
  reg reset_n = 0, raw = 0, result = 0, req = 0, ack_out = 0;
  wire ack_in, req_out, payload, state;
  if (GROUP_SIZE == 0) begin
    async_scan_state #(.WIDTH(1), .INITIAL(1'b1), .LIMIT(LIMIT)) dut(
      .reset_n(reset_n), .state(state), .in_data(result), .in_req(req), .in_ack(ack_in),
      .out_data(payload), .out_req(req_out), .out_ack(ack_out)
    );
  end else begin
    async_reduce_state #(.WIDTH(1), .SIZE(GROUP_SIZE)) dut(
      .reset_n(reset_n), .reduced(result), .in_data(raw), .in_req(req), .in_ack(ack_in),
      .out_data(payload), .out_req(req_out), .out_ack(ack_out)
    );
    assign state = payload;
  end

  reg expected_state = GROUP_SIZE == 0;
  reg [2:0] position = 0, accepted = 0, delivered = 0;
  reg queued = 0, previous_ack = 0;
  wire enqueue = ack_in && !previous_ack;
  wire consume = phase == 0 && req_out && !ack_out && take;
  wire allowed = LIMIT == 0 || accepted < LIMIT;

  always @($global_clock) begin
    phase <= phase + 1'b1;
    previous_ack <= ack_in;
    if (phase == 7) reset_n <= 1;
    if (reset_n) begin
      if (phase == 0) begin
        if (req && ack_in && release_in) req <= 0;
        if (!req && !ack_in && offer) begin
          req <= 1;
          raw <= next_raw;
          result <= next_result;
        end
        if (ack_out && !req_out && release_out) ack_out <= 0;
        if (consume) ack_out <= 1;
      end
      if (enqueue) begin
        assert(allowed && !queued && state == expected_state);
        expected_state <= GROUP_SIZE != 0 && position == 0 ? raw : result;
        if (LIMIT != 0) accepted <= accepted + 1'b1;
        if (GROUP_SIZE == 0 || position == GROUP_SIZE - 1) begin
          position <= 0;
          queued <= 1;
        end else position <= position + 1'b1;
      end
      if (consume) begin
        assert(queued && payload == expected_state);
        queued <= 0;
        if (delivered < 7) delivered <= delivered + 1'b1;
      end
      if (phase == 7) begin
        assert(state == expected_state);
        if (!ack_out) assert(req_out == queued);
        if (req_out) assert(payload == expected_state);
        if (req && !queued && allowed) assert(ack_in);
        if (LIMIT != 0 && !allowed && !previous_ack) assert(!ack_in);
      end
      cover(delivered >= 2 && !queued);
      cover(req_out && !ack_out && req && !ack_in);
      if (LIMIT != 0) cover(delivered == LIMIT && req && !ack_in && !queued);
    end
  end
endmodule
