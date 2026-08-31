module async_progress_formal(input wire clk);
  (* anyseq *) reg buffer_req;
  (* anyseq *) reg fork_req;
  (* anyseq *) reg join_req0, join_req1;
  (* anyseq *) reg merge_req0, merge_req1;
  (* anyseq *) reg [7:0] merge_data0, merge_data1;
  reg past_valid = 1'b0;
  wire buffer_ack, buffer_out_req;
  wire [7:0] buffer_out_data;
  wire fork_ack, fork_out0_req, fork_out1_req;
  wire [7:0] fork_out0_data, fork_out1_data;
  wire join_ack0, join_ack1, join_out_req;
  wire [15:0] join_out_data;
  wire merge_ack0, merge_ack1, merge_out_req;
  wire [7:0] merge_out_data;

  async_buffer #(.WIDTH(8), .DEPTH(1)) buffer_dut(
    8'h5a, buffer_req, buffer_ack, buffer_out_data, buffer_out_req, 1'b1
  );
  async_fork2 #(.WIDTH(8)) fork_dut(
    8'ha5, fork_req, fork_ack,
    fork_out0_data, fork_out0_req, 1'b1,
    fork_out1_data, fork_out1_req, 1'b1
  );
  async_join2 #(.W0(8), .W1(8), .WOUT(16)) join_dut(
    8'h12, join_req0, join_ack0, 8'h34, join_req1, join_ack1,
    join_out_data, join_out_req, 1'b1
  );
  async_merge2_fair #(.WIDTH(8)) merge_dut(
    merge_data0, merge_req0, merge_ack0,
    merge_data1, merge_req1, merge_ack1,
    merge_out_data, merge_out_req, 1'b1, clk
  );

  always @(posedge clk) begin
    // Progress assumptions: every downstream consumer is ready; contending
    // merge producers keep requests asserted until acknowledged.
    assert(!buffer_req || (buffer_out_req && buffer_ack));
    assert(!fork_req || (fork_out0_req && fork_out1_req && fork_ack));
    assert(!(join_req0 && join_req1) || (join_out_req && join_ack0 && join_ack1));
    assert(!merge_out_req || (merge_ack0 ^ merge_ack1));

    if (past_valid && $past(merge_req0 && merge_req1) && merge_req0 && merge_req1) begin
      assert(merge_ack1 != $past(merge_ack1));
    end
    past_valid <= 1'b1;
  end
endmodule
