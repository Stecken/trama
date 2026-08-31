module async_merge2_fair #(
  parameter WIDTH = 32
)(
  input  wire [WIDTH-1:0] in0_data,
  input  wire             in0_req,
  output wire             in0_ack,
  input  wire [WIDTH-1:0] in1_data,
  input  wire             in1_req,
  output wire             in1_ack,
  output wire [WIDTH-1:0] out_data,
  output wire             out_req,
  input  wire             out_ack,
  input  wire             arb_event
);
  // The acknowledgement transition is the local arbitration event clock.
  // Under four-phase handshaking, persistent contention alternates grants.
  reg prefer1 = 1'b0;
  wire select1 = in1_req && (!in0_req || prefer1);
  assign out_data = select1 ? in1_data : in0_data;
  assign out_req = in0_req | in1_req;
  assign in0_ack = out_ack & in0_req & !select1;
  assign in1_ack = out_ack & in1_req & select1;

  always @(posedge arb_event) begin
    if (out_req) prefer1 <= !select1;
  end
endmodule

`ifdef TRAMA_FORMAL
module async_merge2_fair_monitor(
  input wire formal_clk,
  input wire reset_n,
  input wire in0_req,
  input wire in1_req,
  input wire out_req
);
  property fair_merge_output_from_valid_input;
    @(posedge formal_clk) disable iff (!reset_n) out_req |-> (in0_req || in1_req);
  endproperty
  assert property (fair_merge_output_from_valid_input);
endmodule
`endif
