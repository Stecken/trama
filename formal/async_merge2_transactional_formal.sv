module merge_contract #(
  parameter bit FAIR = 1'b0,
  parameter bit PREFER_RIGHT = 1'b0
);
  (* anyseq *) reg [1:0] offer, release_word;
  (* anyseq *) reg [7:0] next_left, next_right;
  (* anyseq *) reg take_word, release_ack;

  reg [2:0] phase = 0;
  reg reset_n = 0;
  reg [1:0] request = 0;
  reg out_ack = 0;
  reg [7:0] left_word = 0, right_word = 0;
  wire [1:0] acknowledge;
  wire out_req;
  wire [7:0] out_data;

  async_merge2_transactional #(.WIDTH(8), .FAIR(FAIR), .PREFER_RIGHT(PREFER_RIGHT)) dut(
    .reset_n(reset_n),
    .in0_req(request[0]), .in0_ack(acknowledge[0]), .in0_data(left_word),
    .in1_req(request[1]), .in1_ack(acknowledge[1]), .in1_data(right_word),
    .out_req(out_req), .out_ack(out_ack), .out_data(out_data)
  );

  // The reservation is the abstract merge choice. Acceptance retires that
  // choice once and advances the preference to the other producer.
  reg reserved = 0, selected_right = 0;
  reg fair_right = 0;
  wire [1:0] selected = selected_right ? 2'b10 : 2'b01;
  wire expected_req = reserved && |(request & selected);
  wire [1:0] expected_ack = reserved && out_ack ? selected : 2'b00;
  wire [1:0] new_offer = offer & ~request & ~expected_ack;
  wire accept = expected_req && !out_ack && take_word;
  reg late_contender = 0, fresh_tie = 0;

  // Both producers and the receiver may stall for arbitrarily many rounds.
  // They interact with the contract so a faulty DUT cannot restrict inputs.
  always @($global_clock) begin
    phase <= phase + 1'b1;
    if (phase == 7)
      reset_n <= 1'b1;

    if (reset_n && phase == 0) begin
      request <= (request & ~(release_word & expected_ack)) | new_offer;
      if (new_offer[0])
        left_word <= next_left;
      if (new_offer[1])
        right_word <= next_right;
      if (accept) begin
        out_ack <= 1'b1;
        fair_right <= !selected_right;
      end else if (out_ack && !expected_req && release_ack) begin
        out_ack <= 1'b0;
      end
      late_contender <= expected_req && !out_ack && |(new_offer & ~selected);
    end

    if (reset_n && phase == 1) begin
      fresh_tie <= !out_ack && !expected_req && (&request);
      if (!out_ack && !expected_req) begin
        reserved <= |request;
        if (&request)
          selected_right <= FAIR ? fair_right : PREFER_RIGHT;
        else
          selected_right <= request[1];
      end
    end

    if (reset_n && (phase == 0 || phase >= 2)) begin
      assert(out_req == expected_req);
      assert(acknowledge == expected_ack);
      if (expected_req)
        assert(out_data == (selected_right ? right_word : left_word));
    end

    if (reset_n && phase == 7) begin
      cover(late_contender && out_req && !out_ack);
      cover(fresh_tie && out_req && (!FAIR || fair_right));
      cover(out_ack && !out_req && acknowledge != 0);
    end
  end
endmodule

module async_merge2_transactional_formal;
  merge_contract priority_left();
  merge_contract #(.PREFER_RIGHT(1'b1)) priority_right();
  merge_contract #(.FAIR(1'b1)) fair();
endmodule
