# TestCPU ISA

TestCPU is the canonical TRAMA demonstration design. It is not RISC-V and not a
full CPU. It is a minimal processor-like asynchronous token-flow graph that
shows the TRAMA method end to end: typed instruction tokens, architectural
RegFile state, speculative values, in-order commit, reference matching, HDL
simulation, Yosys synthesis, bounded local formal checks, and activity/energy
evaluation.

## Instruction Token Model

The input stream carries JSON-like `Instr` tokens. Each token is an object with
an `op` field and the operands required by that opcode. The abstract simulator
decodes one instruction token into one `DecodedInstr` token, then reads
operands from the committed `RegFile`, executes the ALU operation, tags the
result speculative, commits it in order, and writes the committed value back to
the RegFile.

## Register Model

TestCPU has 32 architectural registers, numbered `0..31`.

Register `x0` is fixed zero:

- reads from register 0 always return 0
- writes to register 0 are ignored
- the reference and simulator normalize register 0 to 0

All ALU results are normalized to 32-bit unsigned values.

## Sequential Semantics

The sequential reference interpreter executes the instruction list in order:

1. Decode and validate the instruction shape.
2. Read source operands from the current committed register state.
3. Execute the ALU operation.
4. Commit the result immediately in program order.
5. Write the committed result to `rd`, except that writes to `x0` are ignored.

The TRAMA graph is expected to produce the same final RegFile state as this
reference interpreter for the same input fixture.

## Supported Instructions

- `Nop`
- `MovImm rd imm`
- `Add rd rs1 rs2`
- `AddImm rd rs1 imm`
- `Sub rd rs1 rs2`
- `And rd rs1 rs2`
- `Or rd rs1 rs2`
- `Xor rd rs1 rs2`

Malformed instructions, unknown opcodes, and register IDs outside `0..31` are
rejected by the TestCPU reference interpreter and by the abstract simulator.

## MVP TRAMA Lowering

The canonical TestCPU graph is:

```trama
fn testcpu(instrs: Stream<Instr>) -> Stream<Ack> {
  instrs
    |> decode
    |> read_operands(regs0)
    |> execute_alu
    |> map(fn r => speculative(r))
    |> commit_in_order
    |> map_effect(fn committed => regs0.write(committed.rd, committed.value))
}
```

This uses the same MVP lowering style as the minimal execution pipeline:
`decode`, `read_operands`, and `execute_alu` are built-in pipeline operators,
while RegFile writeback is represented as an explicit effectful service call.

## Limitations

TestCPU deliberately excludes:

- branches and jumps
- memory operations
- interrupts and exceptions
- caches
- out-of-order execution
- rollback, flush, and speculation recovery
- cycle-accurate timing or real silicon power estimation

Formal checks in v1.9 cover local bounded harnesses and trace TestCPU pipeline
obligations. The final-state reference match is a simulation/reference
obligation, not a full SVA proof.

## Future Work

- `Load` and `Store`
- `Branch` and `Jump`
- `MemoryService`
- rollback and flush tokens
- a small RISC-V subset
