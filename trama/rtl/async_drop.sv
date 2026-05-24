module async_drop #(
  parameter int WIDTH = 32
)(
  input  wire [WIDTH-1:0] in_data,
  input  wire             in_req,
  output wire             in_ack
);
  wire unused_data = ^in_data;
  assign in_ack = in_req;
endmodule

`ifdef TRAMA_FORMAL
module async_drop_monitor(
  input wire formal_clk,
  input wire reset_n,
  input wire in_req,
  input wire in_ack
);
  property drop_acks_only_input;
    @(posedge formal_clk) disable iff (!reset_n) in_ack |-> in_req;
  endproperty
  assert property (drop_acks_only_input);
endmodule
`endif
