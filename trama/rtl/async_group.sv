module async_group #(
  parameter WIDTH = 8,
  parameter SIZE = 2,
  parameter bit REDUCE = 1'b0,
  parameter [7:0] OPERATION = "+",
  parameter bit REVERSE = 1'b0,
  parameter RESULT_WIDTH = REDUCE ? WIDTH : WIDTH * SIZE
)(
  input  wire                    reset_n,
  input  wire [WIDTH-1:0]        in_data,
  input  wire                    in_req,
  output wire                    in_ack,
  output wire [RESULT_WIDTH-1:0] out_data,
  output wire                    out_req,
  input  wire                    out_ack
);
  if (REDUCE) begin : reduction
    wire [WIDTH-1:0] reduced;
    async_uint_pair #(.WIDTH(WIDTH), .OPERATION(OPERATION), .REVERSE(REVERSE)) operation(
      out_data, in_data, reduced
    );
    async_reduce_state #(.WIDTH(WIDTH), .SIZE(SIZE)) storage(
      .reset_n(reset_n), .reduced(reduced), .in_data(in_data), .in_req(in_req), .in_ack(in_ack),
      .out_data(out_data), .out_req(out_req), .out_ack(out_ack)
    );
  end else begin : window
    wire [RESULT_WIDTH-1:0] updated;
    if (SIZE == 1)
      assign updated = in_data;
    else
      assign updated = {in_data, out_data[RESULT_WIDTH-1:WIDTH]};
    async_elastic_stage #(.WIDTH(RESULT_WIDTH), .GROUP_SIZE(SIZE)) storage(
      .reset_n(reset_n), .accept_enable(1'b1),
      .in_data(updated), .in_req(in_req), .in_ack(in_ack),
      .out_data(out_data), .out_req(out_req), .out_ack(out_ack)
    );
  end
endmodule

module async_reduce_state #(
  parameter WIDTH = 8,
  parameter SIZE = 2
)(
  input  wire             reset_n,
  input  wire [WIDTH-1:0] reduced, in_data,
  input  wire             in_req,
  output wire             in_ack,
  output wire [WIDTH-1:0] out_data,
  output wire             out_req,
  input  wire             out_ack
);
  wire first_word;
  async_elastic_stage #(.WIDTH(WIDTH), .GROUP_SIZE(SIZE)) storage(
    .reset_n(reset_n), .accept_enable(1'b1), .first_word(first_word),
    .in_data(first_word ? in_data : reduced), .in_req(in_req), .in_ack(in_ack),
    .out_data(out_data), .out_req(out_req), .out_ack(out_ack)
  );
endmodule
