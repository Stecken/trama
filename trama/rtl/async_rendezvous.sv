module async_rendezvous #(
  parameter ARITY = 2,
  parameter WIDTH = 16
)(
  input  wire [WIDTH-1:0] in_data,
  input  wire [ARITY-1:0] in_req,
  output wire [ARITY-1:0] in_ack,
  output wire [WIDTH-1:0] out_data,
  output reg              out_req,
  input  wire             out_ack
);
  // Assert after every input arrives and return low after every input
  // releases its request. The sink keeps ack high between those events.
  always_latch begin
    if (&in_req)
      out_req <= 1'b1;
    else if (~|in_req)
      out_req <= 1'b0;
  end

  assign in_ack = {ARITY{out_ack}};
  assign out_data = in_data;
endmodule
