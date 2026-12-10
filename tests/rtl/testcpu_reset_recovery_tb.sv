module tb_testcpu_reset_recovery;
  reg reset_n=1;
  reg [58:0] instr_data=0;
  reg instr_req=0;
  wire instr_ack;
  wire [31:0] ack_data;
  wire ack_req;
  reg ack_ack=1;
  wire [31:0] r1, r2, r3;

  testcpu_request_core dut(
    .reset_n(reset_n), .instr_data(instr_data), .instr_req(instr_req), .instr_ack(instr_ack),
    .ack_data(ack_data), .ack_req(ack_req), .ack_ack(ack_ack),
    .debug_r1(r1), .debug_r2(r2), .debug_r3(r3)
  );

  task issue_mov_r1;
    input [31:0] value;
    begin
      instr_data=0;
      instr_data[3:0]=4'd1;
      instr_data[8:4]=5'd1;
      instr_data[50:19]=value;
      #1; instr_req=1; #1;
      if (!instr_ack || !ack_req || ack_data !== 32'd1) $fatal(1, "handshake");
      instr_req=0; #1;
    end
  endtask

  initial begin
    $dumpfile("reset_recovery.vcd");
    $dumpvars(0,tb_testcpu_reset_recovery);
    reset_n=0; #2; reset_n=1;
    issue_mov_r1(32'd7);
    if (r1 !== 32'd7) $fatal(1, "pre-reset state");
    reset_n=0; #2;
    if (r1 !== 32'd0 || r2 !== 32'd0 || r3 !== 32'd0) $fatal(1, "reset state");
    reset_n=1; #1;
    issue_mov_r1(32'd9);
    if (r1 !== 32'd9) $fatal(1, "post-reset recovery");
    $display("TESTCPU_RESET_RECOVERY_PASS resets=2 transactions=2");
    $finish;
  end
endmodule
