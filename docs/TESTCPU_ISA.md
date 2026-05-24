# TestCPU ISA

TestCPU is the canonical TRAMA demonstration design. It is not RISC-V and not a
full CPU. It is a minimal processor-like asynchronous token-flow graph that
shows the TRAMA method end to end: typed instruction tokens, architectural
RegFile state, explicit MemoryService state, speculative values, in-order
commit, reference matching, HDL simulation, Yosys synthesis, bounded local
formal checks, and activity/energy evaluation.

## Instruction Token Model

The input stream carries JSON-like `Instr` tokens. Each token is an object with
an `op` field and the operands required by that opcode. The abstract simulator
decodes one instruction token into one `DecodedInstr` token, then reads
operands from the committed `RegFile`, executes the ALU or memory operation,
tags the result speculative, commits it in order, and writes the committed
effect back to the RegFile or MemoryService.

## Register Model

TestCPU has 32 architectural registers, numbered `0..31`.

Register `x0` is fixed zero:

- reads from register 0 always return 0
- writes to register 0 are ignored
- the reference and simulator normalize register 0 to 0

All ALU results are normalized to 32-bit unsigned values.

## Memory Model

TestCPU v2.2 uses the explicit `mem0: MemoryService` model for Load/Store
programs. Memory is a word-addressed architectural state service with 32-bit
words and `UInt<32>` byte addresses. Effective addresses must be 4-byte
aligned and within `0..2^32-1`. Missing memory words read as zero.

Stores update memory only after the explicit commit boundary. A store does not
write the RegFile.

## Sequential Semantics

The sequential reference interpreter executes the instruction list in order:

1. Decode and validate the instruction shape.
2. Read source operands from the current committed register state.
3. Execute the ALU or memory operation.
4. Commit the result immediately in program order.
5. For ALU and Load, write the committed result to `rd`, except that writes to
   `x0` are ignored.
6. For Store, write the committed store value to `mem0` at the effective
   address.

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
- `Load rd base offset`
- `Store rs base offset`

`Load` computes `regs[base] + offset`, validates the effective address, reads
`mem0[address]`, and writes the loaded value to `rd` after commit.

`Store` computes `regs[base] + offset`, validates the effective address, reads
`regs[rs]`, and writes that value to `mem0[address]` after commit.

Malformed instructions, unknown opcodes, register IDs outside `0..31`, and
invalid or unaligned effective addresses are rejected by the TestCPU reference
interpreter and by the abstract simulator.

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

For Load/Store fixtures, the MVP graph declares `mem0: MemoryService` at the
entry boundary:

```trama
fn testcpu(instrs: Stream<Instr>, mem0: MemoryService) -> Stream<Ack> {
  instrs
    |> decode
    |> read_operands(regs0)
    |> execute_alu
    |> map(fn r => speculative(r))
    |> commit_in_order
    |> map_effect(fn committed => regs0.write(committed.rd, committed.value))
}
```

The final writeback node remains the explicit commit boundary. In v2.2, the
simulator/reference path interprets committed `Store` results as ordered
MemoryService writes. This is documented as an MVP lowering, not as a full
general memory pipeline.

## Limitations

TestCPU deliberately excludes:

- branches and jumps
- interrupts and exceptions
- caches
- out-of-order execution
- rollback, flush, and speculation recovery
- cycle-accurate timing or real silicon power estimation
- byte lanes, masks, atomics, MMIO, and cache coherence

Formal checks in v1.9 cover local bounded harnesses and trace TestCPU pipeline
obligations. The final-state reference match is a simulation/reference
obligation, not a full SVA proof.

## Future Work

- `Branch` and `Jump`
- rollback and flush tokens
- a small RISC-V subset
