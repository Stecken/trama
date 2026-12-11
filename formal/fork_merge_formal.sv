module fork_merge_formal;
  (* anyseq *) reg offer, release_request, take, release_ack, start_drain;
  (* anyseq *) reg [7:0] next_word;
  (* anyconst *) reg [2:0] watched_bit;
  reg [2:0] phase = 0;
  reg reset_n = 0, in_req = 0, out_ack = 0;
  reg [7:0] in_data = 0;
  wire in_ack, out_req;
  wire [7:0] out_data;
  trial_async dut(.reset_n(reset_n),
    .c0_ext_data(in_data), .c0_ext_req(in_req), .c0_ext_ack(in_ack),
    .c3_ext_data(out_data), .c3_ext_req(out_req), .c3_ext_ack(out_ack));

  // One slot per arm in TNet. Its atomic fork cannot issue another pair
  // until both copies have left the arms, regardless of the merge policy.
  reg [5:0] expected = 0;
  reg [2:0] count = 0, deliveries = 0, idle_rounds = 0;
  reg draining = 0, saw_stall = 0, waiting = 0;
  wire push = offer && !draining && !in_req && !in_ack;
  wire pop = out_req && !out_ack && (draining || take);
  wire [5:0] remaining = pop ? expected >> 1 : expected;
  wire [2:0] remaining_count = count - pop;

  always @($global_clock) begin
    phase <= phase + 1'b1;
    if (phase == 7)
      reset_n <= 1;
    if (reset_n && phase == 0) begin
      if (push) begin
        in_data <= next_word;
        in_req <= 1;
      end else if (in_ack && (release_request || draining))
        in_req <= 0;

      assert(!waiting || out_req);
      waiting <= out_req && !out_ack && !pop;
      if (out_req && !out_ack) begin
        assert(count > 0);
        assert(out_data[watched_bit] == expected[0]);
        if (!pop)
          saw_stall <= 1;
      end
      if (pop) begin
        out_ack <= 1;
        if (deliveries < 4)
          deliveries <= deliveries + 1'b1;
      end else if (!out_req && (release_ack || draining))
        out_ack <= 0;

      if (push) begin
        assert(remaining_count <= 4);
        expected <= remaining | ({4'b0, {2{next_word[watched_bit]}}} << remaining_count);
        count <= remaining_count + 2;
      end else begin
        expected <= remaining;
        count <= remaining_count;
      end

      // At any point the environment may cease issuing new words and
      // promptly complete both sides of every outstanding handshake.
      if (start_drain)
        draining <= 1;
      if (draining && (count > 0 || in_req || in_ack || out_req || out_ack) && !pop) begin
        assert(idle_rounds < 6);
        idle_rounds <= idle_rounds + 1'b1;
      end else
        idle_rounds <= 0;

      cover(count >= 3 && out_req && !pop);
      cover(draining && count == 0 && deliveries == 4 && saw_stall && !in_req && !in_ack && !out_req && !out_ack);
    end
  end
endmodule
