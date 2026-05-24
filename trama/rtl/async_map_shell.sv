module async_map_shell #(
  parameter int IN_WIDTH = 32,
  parameter int OUT_WIDTH = 32
)(
  input  wire [IN_WIDTH-1:0]  in_data,
  input  wire                 in_req,
  output wire                 in_ack,
  output wire [OUT_WIDTH-1:0] out_data,
  output wire                 out_req,
  input  wire                 out_ack
);
  assign out_data = in_data;
  assign out_req = in_req;
  assign in_ack = out_ack;
endmodule

`ifdef TRAMA_FORMAL
module async_map_shell_monitor(
  input wire formal_clk,
  input wire reset_n,
  input wire in_req,
  input wire out_req
);
  property map_output_requires_input;
    @(posedge formal_clk) disable iff (!reset_n) out_req |-> in_req;
  endproperty
  assert property (map_output_requires_input);
endmodule
`endif
