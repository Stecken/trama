module bundled_data_formal(input wire clk);
  (* anyseq *) reg [7:0] in_data;
  (* anyseq *) reg in_req, out_ack;
  reg past_valid = 1'b0;
  wire buffer_ack, buffer_req;
  wire [7:0] buffer_data;
  wire map_ack, map_req;
  wire [7:0] map_data;
  wire fork_ack, fork_req0, fork_req1;
  wire [7:0] fork_data0, fork_data1;

  async_buffer #(.WIDTH(8), .DEPTH(1)) buffer_dut(
    in_data, in_req, buffer_ack, buffer_data, buffer_req, out_ack
  );
  async_map_shell #(.IN_WIDTH(8), .OUT_WIDTH(8)) map_dut(
    in_data, in_req, map_ack, map_data, map_req, out_ack
  );
  async_fork2 #(.WIDTH(8)) fork_dut(
    in_data, in_req, fork_ack,
    fork_data0, fork_req0, out_ack,
    fork_data1, fork_req1, out_ack
  );

  always @(posedge clk) begin
    // Source contract: while a request is outstanding, data and request stay
    // stable until the consumer acknowledges the transfer.
    if (past_valid && $past(in_req && !out_ack)) begin
      assume(in_req);
      assume(in_data == $past(in_data));
    end

    assert(buffer_req == in_req);
    assert(buffer_data == in_data);
    assert(buffer_ack == out_ack);
    assert(map_req == in_req);
    assert(map_data == in_data);
    assert(map_ack == out_ack);
    assert(fork_req0 == in_req && fork_req1 == in_req);
    assert(fork_data0 == in_data && fork_data1 == in_data);
    assert(fork_ack == (out_ack && out_ack));
    past_valid <= 1'b1;
  end
endmodule
