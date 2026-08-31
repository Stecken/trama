module testcpu_memory(
  input  wire        event_clock,
  input  wire        write_enable,
  input  wire [7:0]  write_word_address,
  input  wire [31:0] write_data,
  input  wire [7:0]  read_word_address,
  output wire [31:0] read_data,
  input  wire [7:0]  probe_word_address,
  output wire [31:0] probe_data
);
  reg [31:0] words [0:255];

  assign read_data = words[read_word_address];
  assign probe_data = words[probe_word_address];

  always @(posedge event_clock) begin
    if (write_enable) words[write_word_address] <= write_data;
  end
endmodule
