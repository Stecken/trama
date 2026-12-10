`timescale 1ns/1ps
module async_handshake_tb;
  reg reset_n = 1;
  reg fork_req = 0, fork_ack0 = 0, fork_ack1 = 0;
  wire fork_ack;
  async_fork2 #(.WIDTH(8)) fanout(
    8'h57, fork_req, fork_ack, , , fork_ack0, , , fork_ack1
  );

  reg [1:0] join_req = 0;
  reg join_ack = 0;
  wire [1:0] input_acks;
  wire [15:0] joined;
  wire join_out_req;
  async_rendezvous #(.ARITY(2), .WIDTH(16)) rendezvous(
    16'h7157, join_req, input_acks, joined, join_out_req, join_ack
  );

  reg left_req = 0, right_req = 0, take = 0;
  wire left_ack, right_ack, offer;
  wire [7:0] word;
  async_merge2_transactional #(.WIDTH(8), .FAIR(1'b1)) arbiter(
    reset_n, 8'h11, left_req, left_ack, 8'h22, right_req, right_ack,
    word, offer, take
  );

  initial begin
    #1; reset_n = 0; #1; reset_n = 1; #1;
    fork_req = 1; fork_ack0 = 1; #1;
    if (fork_ack !== 1'b0) $fatal(1, "fork completed after the first ack");
    fork_ack1 = 1; #1;
    if (fork_ack !== 1'b1) $fatal(1, "fork did not complete");
    fork_req = 0; fork_ack0 = 0; #1;
    if (fork_ack !== 1'b1) $fatal(1, "fork returned before both sinks released");
    fork_ack1 = 0; #1;
    if (fork_ack !== 1'b0) $fatal(1, "fork failed to return to zero");

    join_req = 2'b01; #1;
    if (join_out_req !== 1'b0) $fatal(1, "join fired with one member");
    join_req = 2'b11; #1;
    if (join_out_req !== 1'b1 || joined !== 16'h7157) $fatal(1, "join lost data");
    join_ack = 1; join_req = 2'b10; #1;
    if (join_out_req !== 1'b1 || input_acks !== 2'b11) $fatal(1, "join withdrew a pending ack");
    join_req = 2'b00; #1;
    if (join_out_req !== 1'b0) $fatal(1, "join failed to return to zero");
    join_ack = 0;

    right_req = 1; #1; left_req = 1; #1;
    if (offer !== 1'b1 || word !== 8'h22) $fatal(1, "late contender stole active grant");
    take = 1; #1;
    if ({left_ack, right_ack} !== 2'b01 || word !== 8'h22) $fatal(1, "ack changed winner");
    right_req = 0; #1;
    if (offer !== 1'b0 || right_ack !== 1'b1) $fatal(1, "grant released before ack returned");
    take = 0; #1; right_req = 1; #1;
    if (offer !== 1'b1 || word !== 8'h11) $fatal(1, "left request was lost");
    take = 1; #1; left_req = 0; #1; take = 0; #1;
    if (offer !== 1'b1 || word !== 8'h22) $fatal(1, "queued right request was lost");
    $display("TRAMA_ASYNC_HANDSHAKE_PASS");
    $finish;
  end
endmodule
