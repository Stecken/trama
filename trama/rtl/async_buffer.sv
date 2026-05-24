module async_buffer #(
  parameter int WIDTH = 32,
  parameter int DEPTH = 1
)(
  input  wire [WIDTH-1:0] in_data,
  input  wire             in_req,
  output wire             in_ack,
  output wire [WIDTH-1:0] out_data,
  output wire             out_req,
  input  wire             out_ack
);
  // v1.1 structural shell: elastic storage depth is contractual metadata.
  assign out_data = in_data;
  assign out_req = in_req;
  assign in_ack = out_ack;
endmodule

`ifdef TRAMA_FORMAL
module async_buffer_monitor(
  input wire formal_clk,
  input wire reset_n,
  input wire in_req,
  input wire in_ack,
  input wire out_req,
  input wire out_ack
);
  property buffer_output_requires_input;
    @(posedge formal_clk) disable iff (!reset_n) out_req |-> in_req;
  endproperty
  assert property (buffer_output_requires_input);
endmodule
`endif
