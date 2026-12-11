module async_fork2 #(
  parameter WIDTH = 32
)(
  input  wire [WIDTH-1:0] in_data,
  input  wire             in_req,
  output reg              in_ack,
  output wire [WIDTH-1:0] out0_data,
  output wire             out0_req,
  input  wire             out0_ack,
  output wire [WIDTH-1:0] out1_data,
  output wire             out1_req,
  input  wire             out1_ack
);
  assign out0_data = in_data;
  assign out1_data = in_data;
  assign out0_req = in_req;
  assign out1_req = in_req;
`ifdef TRAMA_FORK_EVENT_STEPS
  always @($global_clock) begin
`else
  always_latch begin
`endif
    if (out0_ack && out1_ack)
      in_ack <= 1'b1;
    else if (!out0_ack && !out1_ack)
      in_ack <= 1'b0;
  end
endmodule

`ifdef TRAMA_FORMAL
module async_fork2_monitor(
  input wire formal_clk,
  input wire reset_n,
  input wire in_req,
  input wire in_ack,
  input wire out0_ack,
  input wire out1_ack
);
  property fork_waits_for_outputs;
    @(posedge formal_clk) disable iff (!reset_n) $rose(in_ack) |-> (out0_ack && out1_ack);
  endproperty
  assert property (fork_waits_for_outputs);
endmodule
`endif
