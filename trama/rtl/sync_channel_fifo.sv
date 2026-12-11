module trama_sync_fifo #(parameter WIDTH = 8, DEPTH = 1) (
  input wire clk, reset_n,
  input wire [WIDTH-1:0] in_data, input wire in_valid, output wire in_ready,
  output wire [WIDTH-1:0] out_data, output wire out_valid, input wire out_ready
);
  localparam PTR_WIDTH = DEPTH > 1 ? $clog2(DEPTH) : 1;
  reg [WIDTH-1:0] words [0:DEPTH-1];
  reg [PTR_WIDTH-1:0] head, tail;
  reg [$clog2(DEPTH+1)-1:0] count;
  assign in_ready = reset_n && count < DEPTH;
  assign out_valid = reset_n && count != 0;
  assign out_data = words[head];
  wire push = in_valid && in_ready;
  wire pop = out_valid && out_ready;
  always @(posedge clk) begin
    if (!reset_n) begin
      head <= 0;
      tail <= 0;
      count <= 0;
    end else begin
      if (push) begin
        words[tail] <= in_data;
        tail <= tail == DEPTH-1 ? 0 : tail + 1'b1;
      end
      if (pop)
        head <= head == DEPTH-1 ? 0 : head + 1'b1;
      case ({push, pop})
        2'b10: count <= count + 1'b1;
        2'b01: count <= count - 1'b1;
        default: count <= count;
      endcase
    end
  end
endmodule
