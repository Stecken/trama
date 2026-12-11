module async_merge2_transactional #(
  parameter WIDTH = 32,
  parameter bit PREFER_RIGHT = 1'b0,
  parameter bit FAIR = 1'b0
)(
  input  wire             reset_n,
  input  wire [WIDTH-1:0] in0_data,
  input  wire             in0_req,
  output wire             in0_ack,
  input  wire [WIDTH-1:0] in1_data,
  input  wire             in1_req,
  output wire             in1_ack,
  output wire [WIDTH-1:0] out_data,
  output wire             out_req,
  input  wire             out_ack
);
  reg [1:0] grant;
  reg next_right;
  wire prefer_right = FAIR ? next_right : PREFER_RIGHT;
  wire [1:0] requests = {in1_req, in0_req};

`ifdef TRAMA_MERGE_EVENT_STEPS
  // The proof separates settled interface events into solver microsteps.
  reg previous_ack = 1'b0;
  always @($global_clock)
    previous_ack <= out_ack;
  wire acknowledge_edge = out_ack && !previous_ack;
`else
  wire acknowledge_edge = 1'b1;
`endif

  // A contender cannot take over a transaction once a grant is made.
`ifdef TRAMA_MERGE_EVENT_STEPS
  always @($global_clock) begin
`else
  always_latch begin
`endif
    if (!reset_n)
      grant <= 2'b00;
    else if (!out_ack && !(|(grant & requests))) begin
      if (in1_req && (!in0_req || prefer_right))
        grant <= 2'b10;
      else if (in0_req)
        grant <= 2'b01;
      else
        grant <= 2'b00;
    end
  end

`ifdef TRAMA_MERGE_EVENT_STEPS
  always @($global_clock) begin
`else
  always @(posedge out_ack or negedge reset_n) begin
`endif
    if (!reset_n)
      next_right <= 1'b0;
    else if (acknowledge_edge)
      next_right <= grant[0];
  end

  assign out_data = grant[1] ? in1_data : in0_data;
`ifdef TRAMA_NANGATE45_MERGE_DELAY
  // This Nangate45 implementation delays the public offer while the selected
  // data settles. The extracted skew sweep checks this specific mapping.
  wire [24:0] request_path;
  assign request_path[0] = |(grant & requests);
  for (genvar i=0; i<24; i=i+1) begin : offer_delay
    (* keep, dont_touch *) INV_X1 phase_delay (.A(request_path[i]), .ZN(request_path[i+1]));
  end
  assign out_req = request_path[24];
`else
  assign out_req = |(grant & requests);
`endif
  assign in0_ack = grant[0] && out_ack;
  assign in1_ack = grant[1] && out_ack;
endmodule
