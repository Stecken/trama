// The formal build gives each local transition one solver microstep. This
// exposes the event ordering without collapsing a latch and its receiver
// into a combinational loop in a multiclock-to-SMT conversion.
`ifdef TRAMA_ELASTIC_EVENT_STEPS
`define TRAMA_ELASTIC_LATCH always @($global_clock)
`define TRAMA_ELASTIC_EDGE(signal) always @($global_clock)
`define TRAMA_ELASTIC_NOR(q,a,b) always @($global_clock) q <= ~(a | b)
`define TRAMA_ELASTIC_FEEDBACK reg
`else
`define TRAMA_ELASTIC_LATCH always_latch
`define TRAMA_ELASTIC_EDGE(signal) always @(posedge signal or negedge reset_n)
`define TRAMA_ELASTIC_NOR(q,a,b) assign q = ~(a | b)
`define TRAMA_ELASTIC_FEEDBACK wire
`endif

module async_elastic_stage #(
  parameter WIDTH = 32,
  parameter INITIAL_VALID = 1'b0,
  parameter [WIDTH-1:0] INITIAL_DATA = {WIDTH{1'b0}},
  parameter GROUP_SIZE = 1
)(
  input  wire             reset_n,
  input  wire             accept_enable,
  input  wire [WIDTH-1:0] in_data,
  input  wire             in_req,
  output reg              in_ack,
  output reg  [WIDTH-1:0] out_data,
  output reg              out_req,
  input  wire             out_ack,
  output wire             first_word
);
  reg received, sent;
  wire full = received != sent;
`ifdef TRAMA_ELASTIC_EVENT_STEPS
  reg previous_in_ack = 0, previous_out_ack = 0;
  always @($global_clock) begin
    previous_in_ack <= in_ack;
    previous_out_ack <= out_ack;
  end
  wire receive_edge = in_ack && !previous_in_ack;
  wire send_edge = out_ack && !previous_out_ack;
`else
  wire receive_edge = 1'b1, send_edge = 1'b1;
`endif

  wire last_word;
  if (GROUP_SIZE == 1) begin : single_word
    assign first_word = 1'b1;
    assign last_word = 1'b1;
  end else begin : grouped_words
    localparam INDEX_WIDTH = $clog2(GROUP_SIZE);
    reg [INDEX_WIDTH-1:0] index;
    assign first_word = index == 0;
    assign last_word = index == INDEX_WIDTH'(GROUP_SIZE - 1);
    `TRAMA_ELASTIC_EDGE(in_ack) begin
      if (!reset_n)
        index <= 0;
      else if (receive_edge)
        index <= last_word ? {INDEX_WIDTH{1'b0}} : index + 1'b1;
    end
  end

  // Acknowledge one incoming request. The acknowledgment stays high even
  // if the consumer frees the slot before the producer lowers its request.
`ifdef TRAMA_ASIC_SR_CONTROL
  // Separate set/reset paths prevent a blocked request opening a data
  // latch before its enable closes in a standard-cell implementation.
  (* keep *) wire in_ack_set = reset_n && in_req && accept_enable && !full;
  (* keep *) wire in_ack_clear = !reset_n || !in_req;
  (* keep *) `TRAMA_ELASTIC_FEEDBACK in_ack_bar;
  `TRAMA_ELASTIC_NOR(in_ack_bar, in_ack_set, in_ack);
  `TRAMA_ELASTIC_NOR(in_ack, in_ack_clear, in_ack_bar);
`else
  `TRAMA_ELASTIC_LATCH begin
    if (!reset_n || !in_req)
      in_ack <= 1'b0;
    else if (accept_enable && !full)
      in_ack <= 1'b1;
  end
`endif

  `TRAMA_ELASTIC_EDGE(in_ack) begin
    if (!reset_n) begin
      out_data <= INITIAL_DATA;
      received <= INITIAL_VALID;
    end else if (receive_edge) begin
      out_data <= in_data;
      if (last_word)
        received <= !sent;
    end
  end

  // A legal consumer raises ack once for each offered word. Leaving the
  // request low while ack is high prevents the next word reusing that ack.
  `TRAMA_ELASTIC_EDGE(out_ack) begin
    if (!reset_n)
      sent <= 1'b0;
    else if (send_edge)
      sent <= received;
  end

  // Return the request after the consume event has actually emptied the
  // slot. Dropping it combinationally on ack would feed a narrow ack pulse
  // back into the next stage before the ownership transition could finish.
`ifdef TRAMA_ASIC_SR_CONTROL
  (* keep *) wire out_req_set = reset_n && full && !out_ack;
  (* keep *) wire out_req_clear = !reset_n || !full;
  (* keep *) `TRAMA_ELASTIC_FEEDBACK out_req_bar;
  `TRAMA_ELASTIC_NOR(out_req_bar, out_req_set, out_req);
  `TRAMA_ELASTIC_NOR(out_req, out_req_clear, out_req_bar);
`else
  `TRAMA_ELASTIC_LATCH begin
    if (!reset_n || !full)
      out_req <= 1'b0;
    else if (!out_ack)
      out_req <= 1'b1;
  end
`endif
endmodule

`undef TRAMA_ELASTIC_LATCH
`undef TRAMA_ELASTIC_EDGE
`undef TRAMA_ELASTIC_NOR
`undef TRAMA_ELASTIC_FEEDBACK

module async_elastic_buffer #(
  parameter WIDTH = 32,
  parameter DEPTH = 1,
  parameter INITIAL_VALID = 1'b0,
  parameter [WIDTH-1:0] INITIAL_DATA = {WIDTH{1'b0}}
)(
  input  wire             reset_n,
  input  wire [WIDTH-1:0] in_data,
  input  wire             in_req,
  output wire             in_ack,
  output wire [WIDTH-1:0] out_data,
  output wire             out_req,
  input  wire             out_ack
);
  wire [WIDTH-1:0] payload [0:DEPTH];
  wire [DEPTH:0] req, ack;
  assign payload[0] = in_data;
  assign req[0] = in_req;
  assign in_ack = ack[0];
  assign out_data = payload[DEPTH];
  assign out_req = req[DEPTH];
  assign ack[DEPTH] = out_ack;

  for (genvar index = 0; index < DEPTH; index = index + 1) begin : stages
    async_elastic_stage #(
      .WIDTH(WIDTH), .INITIAL_VALID(INITIAL_VALID && index == DEPTH - 1),
      .INITIAL_DATA(INITIAL_DATA)
    ) stage(
      .reset_n(reset_n), .accept_enable(1'b1),
      .in_data(payload[index]), .in_req(req[index]), .in_ack(ack[index]),
      .out_data(payload[index + 1]), .out_req(req[index + 1]), .out_ack(ack[index + 1])
    );
  end
endmodule
