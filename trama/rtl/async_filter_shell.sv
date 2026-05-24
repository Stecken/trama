module async_filter_shell #(
  parameter int WIDTH = 32,
  parameter PASS = 1'b1
)(
  input  wire [WIDTH-1:0] in_data,
  input  wire             in_req,
  output wire             in_ack,
  output wire [WIDTH-1:0] out_data,
  output wire             out_req,
  input  wire             out_ack
);
  assign out_data = in_data;
  assign out_req = in_req & PASS;
  assign in_ack = PASS ? out_ack : in_req;
endmodule

`ifdef TRAMA_FORMAL
module async_filter_shell_monitor(
  input wire formal_clk,
  input wire reset_n,
  input wire in_req,
  input wire out_req
);
  property filter_output_requires_input;
    @(posedge formal_clk) disable iff (!reset_n) out_req |-> in_req;
  endproperty
  assert property (filter_output_requires_input);
endmodule
`endif
