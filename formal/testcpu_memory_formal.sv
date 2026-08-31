module testcpu_memory_formal(input wire clk);
  (* anyseq *) reg write_enable;
  (* anyseq *) reg [7:0] write_word_address;
  (* anyseq *) reg [31:0] write_data;
  (* anyseq *) reg [7:0] read_word_address;
  (* anyconst *) reg [7:0] probe_word_address;
  reg past_valid = 1'b0;
  wire [31:0] read_data, probe_data;

  testcpu_memory dut(
    clk, write_enable, write_word_address, write_data,
    read_word_address, read_data, probe_word_address, probe_data
  );

  always @(posedge clk) begin
    past_valid <= 1'b1;
    if (past_valid) begin
      if ($past(write_enable) && $past(write_word_address) == probe_word_address)
        assert(probe_data == $past(write_data));
      else
        assert(probe_data == $past(probe_data));
    end
    if (read_word_address == probe_word_address) assert(read_data == probe_data);
  end
endmodule
