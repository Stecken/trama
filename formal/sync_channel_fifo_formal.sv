module sync_channel_fifo_formal #(parameter DEPTH=1) (
  input wire clk, reset_n, in_valid, out_ready, input wire [2:0] in_data
);
  wire in_ready, out_valid;
  wire [2:0] out_data;
  trama_sync_fifo #(.WIDTH(3), .DEPTH(DEPTH)) dut (
    clk, reset_n, in_data, in_valid, in_ready, out_data, out_valid, out_ready
  );
  reg initialized=0;
  reg [$clog2(DEPTH+1)-1:0] used;
  reg [2:0] queue[0:DEPTH-1];
  wire push=in_valid && in_ready;
  wire pop=out_valid && out_ready;
  always @(posedge clk) begin
    if (!initialized) assume(!reset_n);
    initialized <= 1;
    if (!reset_n) begin
      assert(!in_ready && !out_valid);
      used <= 0;
    end else begin
      assert(used <= DEPTH);
      assert(in_ready == (used < DEPTH));
      assert(out_valid == (used != 0));
      if (out_valid) assert(out_data == queue[0]);
      if (pop) begin
        for (integer i=0; i+1<DEPTH; i=i+1) queue[i] <= queue[i+1];
      end
      if (push) queue[used-pop] <= in_data;
      used <= used + push - pop;
      cover(used == DEPTH && !out_ready);
      cover(push && pop);
    end
    if (initialized) cover(!reset_n && used == DEPTH);
  end
endmodule
