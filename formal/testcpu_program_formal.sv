module testcpu_program_formal(
  input wire        step_clk,
  input wire        reset_n,
  input wire [8:0]  program_length,
  input wire        program_write_enable,
  input wire [7:0]  program_write_address,
  input wire [58:0] program_write_data,
  input wire [7:0]  observed_data_word,
  input wire [7:0]  observed_instruction
);
  reg past_valid = 1'b0;

  wire done;
  wire [7:0] pc;
  wire [15:0] redirects;
  testcpu_program_core dut(
    .reset_n(reset_n), .step_req(step_clk), .program_length(program_length),
    .program_write_clock(step_clk), .program_write_enable(program_write_enable),
    .program_write_address(program_write_address), .program_write_data(program_write_data),
    .done(done), .debug_pc(pc), .debug_flush_count(redirects),
    .debug_r1(), .debug_r2(), .debug_r3()
  );

  reg [8:0] reference_pc;
  reg [15:0] reference_redirects;
  reg [31:0] reference_regs [0:31];
  integer i;
  wire active = reference_pc < program_length;
  wire [58:0] instruction = dut.imem[reference_pc[7:0]];
  wire [3:0] opcode = instruction[3:0];
  wire [4:0] destination = instruction[8:4];
  wire [4:0] source_a = instruction[13:9];
  wire [4:0] source_b = instruction[18:14];
  wire [31:0] immediate = instruction[50:19];
  wire [7:0] target = instruction[58:51];
  wire [31:0] a = reference_regs[source_a];
  wire [31:0] b = reference_regs[source_b];
  wire [31:0] byte_address = a + immediate;
  wire [7:0] word_address = byte_address[9:2];
  wire [8:0] fallthrough = reference_pc + 9'd1;
  wire take_target = opcode == 4'd10 || (opcode == 4'd11 && a == b)
                                     || (opcode == 4'd12 && a != b);
  wire redirect = take_target && {1'b0, target} != fallthrough;
  wire store = reset_n && active && opcode == 4'd9;

  // Interpret both memories as arrays in the reference state. These reads use
  // reference addresses. The assertions below check the update of every cell
  // by checking a fixed, universally quantified address in each array.
  wire [31:0] load_data = dut.state.memory.words[word_address];
  wire [31:0] data_cell = dut.state.memory.words[observed_data_word];
  wire [58:0] instruction_cell = dut.imem[observed_instruction];
  wire [31:0] next_data_cell = store && word_address == observed_data_word ? b : data_cell;
  wire [58:0] next_instruction_cell = program_write_enable &&
      program_write_address == observed_instruction ? program_write_data : instruction_cell;

  always @(posedge step_clk or negedge reset_n) begin
    if (!reset_n) begin
      reference_pc <= 0;
      reference_redirects <= 0;
      for (i = 0; i < 32; i = i + 1) reference_regs[i] <= 0;
    end else if (active) begin
      reference_pc <= take_target ? {1'b0, target} : fallthrough;
      if (redirect) reference_redirects <= reference_redirects + 16'd1;
      if (destination != 0) begin
        case (opcode)
          4'd1: reference_regs[destination] <= immediate;
          4'd2: reference_regs[destination] <= a + b;
          4'd3: reference_regs[destination] <= byte_address;
          4'd4: reference_regs[destination] <= a - b;
          4'd5: reference_regs[destination] <= a & b;
          4'd6: reference_regs[destination] <= a | b;
          4'd7: reference_regs[destination] <= a ^ b;
          4'd8: reference_regs[destination] <= load_data;
          default: begin end
        endcase
      end
    end
  end

  genvar register_index;
  for (register_index = 0; register_index < 32; register_index = register_index + 1) begin : compare_registers
    always @(posedge step_clk) begin
      if (past_valid) assert(dut.state.regs[register_index] == reference_regs[register_index]);
    end
  end

  always @(posedge step_clk) begin
    past_valid <= 1'b1;
    if (!past_valid) assume(!reset_n);
    assume(program_length <= 9'd256);
    if (reset_n) assume(!program_write_enable);
    if (past_valid) begin
      assume(program_length == $past(program_length));
      assume(observed_data_word == $past(observed_data_word));
      assume(observed_instruction == $past(observed_instruction));
      assert(done == !active);
      assert(dut.pc == reference_pc);
      assert(pc == reference_pc[7:0]);
      assert(redirects == reference_redirects);
      assert(data_cell == $past(next_data_cell));
      assert(instruction_cell == $past(next_instruction_cell));
    end
  end

  // Write and reload nonzero data. The branch uses the loaded register to
  // skip an in-range store, and the request after halt also sees a store.
  wire [58:0] wrong_path_instruction = dut.imem[fallthrough[7:0]];
  reg [3:0] valid_history = 0;
  always @(posedge step_clk) begin
    valid_history <= {valid_history[2:0], reset_n};
    cover((&valid_history) && reset_n && done && $past(done && opcode == 4'd9) &&
          $past(active && redirect && fallthrough < program_length, 2) &&
          $past(wrong_path_instruction[3:0] == 4'd9, 2) &&
          $past(opcode == 4'd11 || opcode == 4'd12, 2) &&
          $past(source_a, 2) == $past(destination, 3) &&
          $past(active && opcode == 4'd8 && destination != 0, 3) &&
          $past(word_address, 3) == $past(word_address, 4) && $past(store && b != 0, 4));
    cover(past_valid && reset_n && done && program_length == 9'd256 && dut.pc == 9'd256 &&
          $past(active && reference_pc == 9'd255 && !take_target));
  end
endmodule
