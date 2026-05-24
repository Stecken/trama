module async_join2 #(
  parameter W0 = 32,
  parameter W1 = 32,
  parameter WOUT = W0 + W1
)(
  input  wire [W0-1:0]   in0_data,
  input  wire            in0_req,
  output wire            in0_ack,
  input  wire [W1-1:0]   in1_data,
  input  wire            in1_req,
  output wire            in1_ack,
  output wire [WOUT-1:0] out_data,
  output wire            out_req,
  input  wire            out_ack
);
  assign out_req = in0_req & in1_req;
  assign in0_ack = out_ack & in1_req;
  assign in1_ack = out_ack & in0_req;

  assign out_data[W0-1:0] = in0_data;
  assign out_data[W0+W1-1:W0] = in1_data;
endmodule

`ifdef TRAMA_FORMAL
module async_join2_monitor(
  input wire formal_clk,
  input wire reset_n,
  input wire in0_req,
  input wire in1_req,
  input wire out_req
);
  property join_waits_for_all_inputs;
    @(posedge formal_clk) disable iff (!reset_n) out_req |-> (in0_req && in1_req);
  endproperty
  assert property (join_waits_for_all_inputs);
endmodule
`endif
