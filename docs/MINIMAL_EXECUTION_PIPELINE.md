# TRAMA v0.8 Minimal Execution Pipeline

TRAMA v0.8 demonstrates the first processor-like asynchronous graph. It is not a CPU implementation. It is a small proof that instruction tokens can flow through decode, operand read, ALU execution, speculative tagging, commit, and architectural RegFile writeback.

## Instruction Tokens

`Instr` tokens are JSON-like instruction records in the abstract simulator. The MVP instructions are:

- `MovImm rd, imm`
- `AddImm rd, rs1, imm`
- `Add rd, rs1, rs2`
- `AndImm rd, rs1, imm`

Register IDs are `0..31`. Values are modeled as `UInt<32>`.

## Decoded Instruction Tokens

`decode.v0.8` consumes one `Instr` token and produces one `DecodedInstr` token. It validates the opcode and register IDs in the abstract simulator.

## Operand Read

`read_operands.v0.8` consumes one `DecodedInstr` token and reads the current committed values from the `RegFile` service. For v0.8, operand reads are serialized against prior writebacks so the abstract simulation matches sequential instruction semantics.

## ALU Execution

`execute_alu.v0.8` consumes one `Operands` token and produces one `ExecResult` token:

```text
ExecResult = { rd: UInt<5>, value: UInt<32> }
```

The result is still plain at the ALU output. The source pipeline explicitly tags it speculative with:

```trama
|> map(fn r => speculative(r))
```

## Speculative Result

`speculative_tag.v0.7` is reused to produce `Speculative<ExecResult>`. A speculative execution result cannot write architectural state.

## Commit Boundary

`commit_in_order.v0.7` is reused to produce `Committed<ExecResult>`. The MVP commit boundary preserves instruction order but does not implement branch recovery, exceptions, or rollback.

## RegFile Writeback

The final writeback is:

```trama
|> map_effect(fn committed => regs0.write(committed.rd, committed.value))
```

This lowers to `regfile.write.v0.7`. The write requires a committed token and writes `committed.value` to `committed.rd`.

## Sequential Reference

The simulator compares the final RegFile state against a sequential reference interpreter for the same instruction input when a minipipe graph is simulated.

## MVP Limitations

TRAMA v0.8 intentionally does not implement:

- branches
- memory
- interrupts
- exceptions
- cache
- out-of-order execution
- rollback
- branch prediction
- full RISC-V

## Future Work

Later versions may add branch instructions, memory operations, rollback, precise exceptions, and a small RISC-V-like subset.
