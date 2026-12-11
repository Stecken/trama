module async_counter #(parameter integer CALLS = 1)(
  input  wire        reset_n,
  input  wire [31:0] initial_state,
  output wire [31:0] current_state,
  input  wire [31:0] in_data,
  input  wire        in_req,
  output wire        in_ack,
  output wire [31:0] out_data,
  output wire        out_req,
  input  wire        out_ack
);
  reg used;
  assign current_state = used ? out_data : initial_state;
  // Each subsequent adjacent inc receives the value returned by its predecessor.
  wire [31:0] updated = (current_state + in_data) << (CALLS-1);

  always @(posedge in_ack or negedge reset_n) begin
    if (!reset_n)
      used <= 1'b0;
    else
      used <= 1'b1;
  end

  async_elastic_stage #(.WIDTH(32)) response(
    .reset_n(reset_n), .accept_enable(1'b1),
    .in_data(updated), .in_req(in_req), .in_ack(in_ack),
    .out_data(out_data), .out_req(out_req), .out_ack(out_ack)
  );
endmodule
