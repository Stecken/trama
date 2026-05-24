module async_merge2_priority #(
  parameter int WIDTH = 32,
  parameter PREFER_RIGHT = 1'b0
)(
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
  wire choose_right = PREFER_RIGHT ? in1_req : (!in0_req && in1_req);
  wire choose_left = PREFER_RIGHT ? (!in1_req && in0_req) : in0_req;

  assign out_data = choose_right ? in1_data : in0_data;
  assign out_req = in0_req | in1_req;
  assign in0_ack = out_ack & choose_left;
  assign in1_ack = out_ack & choose_right;
endmodule

`ifdef TRAMA_FORMAL
module async_merge2_priority_monitor(
  input wire formal_clk,
  input wire reset_n,
  input wire in0_req,
  input wire in1_req,
  input wire out_req
);
  property merge_output_from_valid_input;
    @(posedge formal_clk) disable iff (!reset_n) out_req |-> (in0_req || in1_req);
  endproperty
  assert property (merge_output_from_valid_input);
endmodule
`endif
