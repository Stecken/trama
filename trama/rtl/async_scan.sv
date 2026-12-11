module async_uint_pair #(
  parameter WIDTH = 8,
  parameter [7:0] OPERATION = "+",
  parameter bit REVERSE = 1'b0
)(
  input  wire [WIDTH-1:0] state, value,
  output reg  [WIDTH-1:0] result
);
  wire [WIDTH-1:0] left = REVERSE ? value : state;
  wire [WIDTH-1:0] right = REVERSE ? state : value;
  always @* begin
    case (OPERATION)
      "+": result = left + right;
      "-": result = left - right;
      "*": result = left * right;
      "&": result = left & right;
      "|": result = left | right;
      "^": result = left ^ right;
      default: result = {WIDTH{1'bx}};
    endcase
  end
endmodule

module async_scan #(
  parameter WIDTH = 8,
  parameter [WIDTH-1:0] INITIAL = 0,
  parameter [7:0] OPERATION = "+",
  parameter bit REVERSE = 1'b0,
  parameter integer LIMIT = 0
)(
  input  wire             reset_n,
  input  wire [WIDTH-1:0] in_data,
  input  wire             in_req,
  output wire             in_ack,
  output wire [WIDTH-1:0] out_data,
  output wire             out_req,
  input  wire             out_ack
);
  wire [WIDTH-1:0] state;
  wire [WIDTH-1:0] updated;
  async_uint_pair #(.WIDTH(WIDTH), .OPERATION(OPERATION), .REVERSE(REVERSE)) update_state(
    state, in_data, updated
  );
  async_scan_state #(.WIDTH(WIDTH), .INITIAL(INITIAL), .LIMIT(LIMIT)) storage(
    .reset_n(reset_n), .state(state), .in_data(updated), .in_req(in_req), .in_ack(in_ack),
    .out_data(out_data), .out_req(out_req), .out_ack(out_ack)
  );
endmodule

module async_scan_state #(
  parameter WIDTH = 8,
  parameter [WIDTH-1:0] INITIAL = 0,
  parameter integer LIMIT = 0
)(
  input  wire             reset_n,
  output reg  [WIDTH-1:0] state,
  input  wire [WIDTH-1:0] in_data,
  input  wire             in_req,
  output wire             in_ack,
  output wire [WIDTH-1:0] out_data,
  output wire             out_req,
  input  wire             out_ack
);
  wire accept_enable;
`ifdef TRAMA_ELASTIC_EVENT_STEPS
  reg previous_in_ack = 0;
  always @($global_clock) previous_in_ack <= in_ack;
  wire accepted = in_ack && !previous_in_ack;
`define TRAMA_SCAN_EDGE always @($global_clock)
`else
  wire accepted = 1'b1;
`define TRAMA_SCAN_EDGE always @(posedge in_ack or negedge reset_n)
`endif

  `TRAMA_SCAN_EDGE begin
    if (!reset_n)
      state <= INITIAL;
    else if (accepted)
      state <= in_data;
  end

  if (LIMIT > 0) begin : bounded
    localparam REMAINING_WIDTH = $clog2(LIMIT + 1);
    reg [REMAINING_WIDTH-1:0] remaining;
    assign accept_enable = remaining != 0;
    `TRAMA_SCAN_EDGE begin
      if (!reset_n)
        remaining <= REMAINING_WIDTH'(LIMIT);
      else if (accepted && remaining != 0)
        remaining <= remaining - 1'b1;
    end
  end else begin : unbounded
    assign accept_enable = 1'b1;
  end

  async_elastic_stage #(.WIDTH(WIDTH)) output_slot(
    .reset_n(reset_n), .accept_enable(accept_enable),
    .in_data(in_data), .in_req(in_req), .in_ack(in_ack),
    .out_data(out_data), .out_req(out_req), .out_ack(out_ack)
  );
`undef TRAMA_SCAN_EDGE
endmodule
