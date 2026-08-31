module testcpu_step_formal;
  (* anyconst *) reg [3:0] op;
  (* anyconst *) reg [4:0] rd;
  (* anyconst *) reg [31:0] lhs, rhs, imm, memory_read_data;
  (* anyconst *) reg instr_req, ack_ack;
  wire register_write_enable, memory_write_enable;
  wire [31:0] register_write_data, memory_address, memory_write_data;
  wire instr_ack, ack_req;
  wire [31:0] ack_data;

  testcpu_step dut(
    op, rd, lhs, rhs, imm, memory_read_data,
    register_write_enable, register_write_data,
    memory_write_enable, memory_address, memory_write_data
  );
  testcpu_request_handshake handshake(
    instr_req, ack_ack, instr_ack, ack_data, ack_req
  );

  function [31:0] reference_result;
    input [3:0] reference_op;
    begin
      case (reference_op)
        4'd1: reference_result = imm;
        4'd2: reference_result = lhs + rhs;
        4'd3: reference_result = lhs + imm;
        4'd4: reference_result = lhs - rhs;
        4'd5: reference_result = lhs & rhs;
        4'd6: reference_result = lhs | rhs;
        4'd7: reference_result = lhs ^ rhs;
        4'd8: reference_result = memory_read_data;
        default: reference_result = 32'b0;
      endcase
    end
  endfunction

  always @* begin
    assert(register_write_enable == ((rd != 0) && (op >= 1) && (op <= 8)));
    if (register_write_enable) assert(register_write_data == reference_result(op));
    assert(memory_write_enable == (op == 9));
    assert(memory_address == lhs + imm);
    assert(memory_write_data == rhs);
    assert(ack_req == instr_req);
    assert(instr_ack == ack_ack);
    assert(ack_data == 32'd1);
  end
endmodule
