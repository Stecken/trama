module merge_fifo_scoreboard #(
  parameter WIDTH = 1
)(
  input wire reset_n,
  input wire enqueue,
  input wire [WIDTH-1:0] input_word,
  input wire inspect_head,
  input wire dequeue,
  input wire [WIDTH-1:0] output_word,
  output reg [1:0] occupancy = 0
);
  reg [WIDTH-1:0] first_word, second_word;

  always @($global_clock) begin
    if (reset_n) begin
      if (inspect_head) begin
        assert(occupancy != 0);
        assert(output_word == first_word);
      end

      case ({enqueue, dequeue})
        2'b10: begin
          assert(occupancy < 2);
          occupancy <= occupancy + 1'b1;
          if (occupancy == 0)
            first_word <= input_word;
          else
            second_word <= input_word;
        end
        2'b01: begin
          occupancy <= occupancy - 1'b1;
          first_word <= second_word;
        end
        2'b11: begin
          if (occupancy == 1)
            first_word <= input_word;
          else begin
            first_word <= second_word;
            second_word <= input_word;
          end
        end
      endcase
    end
  end
endmodule

module async_merge_fifo_formal;
  localparam PAYLOAD_WIDTH = 1;
  localparam WORD_WIDTH = PAYLOAD_WIDTH + 1;
  (* anyseq *) reg [1:0] offer, release_word;
  (* anyseq *) reg [PAYLOAD_WIDTH-1:0] next_left, next_right;
  (* anyseq *) reg take_word, release_ack;

  reg [2:0] phase = 0;
  reg reset_n = 0;
  reg [1:0] request = 0, previous_ack = 0;
  reg [PAYLOAD_WIDTH-1:0] left_word = 0, right_word = 0;
  reg out_ack = 0;
  wire [1:0] acknowledge, queued_req, queued_ack;
  wire [WORD_WIDTH-1:0] queued_left, queued_right, merged_word, out_word;
  wire merged_req, merged_ack, out_req;

  async_elastic_buffer #(.WIDTH(WORD_WIDTH), .DEPTH(1)) left(
    reset_n, {1'b0, left_word}, request[0], acknowledge[0], queued_left, queued_req[0], queued_ack[0]
  );
  async_elastic_buffer #(.WIDTH(WORD_WIDTH), .DEPTH(1)) right(
    reset_n, {1'b1, right_word}, request[1], acknowledge[1], queued_right, queued_req[1], queued_ack[1]
  );
  async_merge2_transactional #(.WIDTH(WORD_WIDTH), .FAIR(1'b1)) merge(
    reset_n, queued_left, queued_req[0], queued_ack[0], queued_right, queued_req[1], queued_ack[1],
    merged_word, merged_req, merged_ack
  );
  async_elastic_buffer #(.WIDTH(WORD_WIDTH), .DEPTH(1)) output_fifo(
    reset_n, merged_word, merged_req, merged_ack, out_word, out_req, out_ack
  );

  wire [1:0] new_offer = offer & ~request & ~acknowledge;
  wire [1:0] enqueue = acknowledge & ~previous_ack;
  wire inspect_head = reset_n && phase == 0 && out_req && !out_ack;
  wire dequeue = inspect_head && take_word;
  wire from_right = out_word[WORD_WIDTH-1];
  wire [PAYLOAD_WIDTH-1:0] payload = out_word[PAYLOAD_WIDTH-1:0];
  wire [1:0] left_count, right_count;
  wire [2:0] occupancy = {1'b0, left_count} + {1'b0, right_count};
  reg [1:0] seen_delivery = 0;

  // Each producer has its own abstract FIFO of accepted but undelivered
  // words. The source bit stays with the payload through the common path.
  merge_fifo_scoreboard #(.WIDTH(PAYLOAD_WIDTH)) left_order(
    reset_n, enqueue[0], left_word, inspect_head && !from_right,
    dequeue && !from_right, payload, left_count
  );
  merge_fifo_scoreboard #(.WIDTH(PAYLOAD_WIDTH)) right_order(
    reset_n, enqueue[1], right_word, inspect_head && from_right,
    dequeue && from_right, payload, right_count
  );

  always @($global_clock) begin
    phase <= phase + 1'b1;
    previous_ack <= acknowledge;
    if (phase == 7)
      reset_n <= 1'b1;

    if (reset_n && phase == 0) begin
      request <= (request & ~(acknowledge & release_word)) | new_offer;
      if (new_offer[0])
        left_word <= next_left;
      if (new_offer[1])
        right_word <= next_right;
      if (dequeue) begin
        out_ack <= 1'b1;
        seen_delivery[from_right] <= 1'b1;
      end else if (out_ack && !out_req && release_ack) begin
        out_ack <= 1'b0;
      end
      assert(occupancy <= 3);
      cover(occupancy == 3 && inspect_head && !take_word);
      cover(seen_delivery == 2'b11 && occupancy == 0);
    end
  end
endmodule
