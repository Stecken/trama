module testcpu_arch_state_formal(input wire clk);
  reg reset_n = 1'b0;
  (* anyseq *) reg [3:0] op;
  (* anyseq *) reg [4:0] rd, rs1, rs2;
  (* anyseq *) reg [31:0] imm;
  (* anyconst *) reg [4:0] register_probe;
  reg [31:0] reference_regs [0:31];
  reg past_valid = 1'b0;
  integer i;

  wire [31:0] debug_r1, debug_r2, debug_r3;
  wire [31:0] register_probe_data, unused_memory_probe_data;
  wire [1023:0] register_state_flat;
  wire [31:0] rs1_data, rs2_data;
  testcpu_arch_state dut(
    reset_n, clk, 1'b1, op, rd, rs1, rs2, imm,
    debug_r1, debug_r2, debug_r3,
    register_probe, 8'b0, register_probe_data, unused_memory_probe_data,
    register_state_flat, rs1_data, rs2_data
  );

  always @(posedge clk) begin
    past_valid <= 1'b1;
    reset_n <= 1'b1;

    if (past_valid) begin
      assume(op <= 4'd7);
      assert(register_probe_data == reference_regs[register_probe]);
      for (i=0; i<32; i=i+1) begin
        assert(register_state_flat[i*32 +: 32] == reference_regs[i]);
      end
      assert(debug_r1 == reference_regs[1]);
      assert(debug_r2 == reference_regs[2]);
      assert(debug_r3 == reference_regs[3]);
    end

    if (!reset_n) begin
      for (i=0; i<32; i=i+1) reference_regs[i] <= 32'b0;
    end else begin
      case (op)
        4'd1: if (rd != 0) reference_regs[rd] <= imm;
        4'd2: if (rd != 0) reference_regs[rd] <= reference_regs[rs1] + reference_regs[rs2];
        4'd3: if (rd != 0) reference_regs[rd] <= reference_regs[rs1] + imm;
        4'd4: if (rd != 0) reference_regs[rd] <= reference_regs[rs1] - reference_regs[rs2];
        4'd5: if (rd != 0) reference_regs[rd] <= reference_regs[rs1] & reference_regs[rs2];
        4'd6: if (rd != 0) reference_regs[rd] <= reference_regs[rs1] | reference_regs[rs2];
        4'd7: if (rd != 0) reference_regs[rd] <= reference_regs[rs1] ^ reference_regs[rs2];
        default: begin end
      endcase
      reference_regs[0] <= 32'b0;
    end
  end
endmodule
