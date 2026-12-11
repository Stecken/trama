`timescale 1ps/1ps
module merge_routed_contention_tb;
  reg reset_n=1, in0_req=0, in1_req=0, out_ack=0;
  reg [31:0] in0_data=0, in1_data=0, held;
  wire in0_ack, in1_ack, out_req;
  wire [31:0] out_data;
  reg holding=0;
  integer skew_ps, round_index, delivered, winner, seen;
  time launched [0:1];
  async_merge2_transactional dut(.*);

  always @(out_req or out_data)
    if (holding && (out_req !== 1'b1 || out_data !== held))
      $fatal(1, "offer changed during receiver stall");

  always @(in0_ack or in1_ack)
    if (in0_ack === 1'b1 && in1_ack === 1'b1) $fatal(1, "overlapping producer acknowledgments");

  initial begin
    $sdf_annotate("annotated.sdf", dut);
    if (!$value$plusargs("SKEW_PS=%d", skew_ps)) $fatal(1, "missing request skew");
    #2000; reset_n=0; #5000; reset_n=1; #5000;
    for (round_index=0; round_index<32; round_index=round_index+1) begin
      in0_data=32'h23450000 ^ (32'h001ec237*round_index);
      in1_data=~in0_data;
      seen=0;
      #2000;
      fork
        begin
          if (skew_ps<0) #(-skew_ps);
          launched[0]=$time; in0_req=1;
          wait (in0_ack===1'b1);
          if (out_data !== in0_data) $fatal(1, "acknowledged wrong left word");
          #1000; in0_req=0; wait (in0_ack===1'b0);
        end
        begin
          if (skew_ps>0) #(skew_ps);
          launched[1]=$time; in1_req=1;
          wait (in1_ack===1'b1);
          if (out_data !== in1_data) $fatal(1, "acknowledged wrong right word");
          #1000; in1_req=0; wait (in1_ack===1'b0);
        end
        begin
          for (delivered=0; delivered<2; delivered=delivered+1) begin
            wait (out_req===1'b1);
            if (out_data === in0_data && in0_req) winner=0;
            else if (out_data === in1_data && in1_req) winner=1;
            else $fatal(1, "offered data invalid at request edge");
            if (seen & (1<<winner)) $fatal(1, "duplicate offer");
            seen=seen | (1<<winner);
            $display("MERGE_OFFER %0d %0d %0d %0d", round_index, delivered, winner, $time-launched[winner]);
            held=out_data; holding=1; #8000; holding=0;
            out_ack=1; wait (out_req===1'b0); #1500; out_ack=0;
          end
        end
      join
      if (seen!=3) $fatal(1, "lost offer");
      #2000;
    end
    $display("MERGE_CONTENTION_PASS"); $finish;
  end
  initial begin #3000000; $fatal(1, "contention watchdog"); end
endmodule
