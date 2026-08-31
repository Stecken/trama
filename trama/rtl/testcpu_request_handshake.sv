module testcpu_request_handshake(
  input  wire        instr_req,
  input  wire        ack_ack,
  output wire        instr_ack,
  output wire [31:0] ack_data,
  output wire        ack_req
);
  assign ack_data = 32'd1;
  assign ack_req = instr_req;
  assign instr_ack = ack_ack;
endmodule
