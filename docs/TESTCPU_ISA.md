# TestCPU ISA

TestCPU is TRAMA’s small instruction-set demonstrator. It uses typed
instruction tokens, architectural registers and memory, and in-order commit.
The project includes an executable TNet model, a sequential reference, and
separate request-stream and program-driven RTL implementations. The
[claims matrix](CLAIMS_MATRIX.md) records the scope of their comparisons.

## Instruction Token Model

The input stream carries JSON-like `Instr` tokens. Each token is an object with
an `op` field and the operands required by that opcode. The abstract simulator
decodes one instruction token into one `DecodedInstr` token, then reads
operands from the committed `RegFile`, executes the ALU or memory operation,
tags the result speculative, commits it in order, and writes the committed
effect back to the RegFile or MemoryService.

The RTL boundary has a canonical 59-bit packed representation. From least to
most significant bit it contains `op[3:0]`, `rd[4:0]`, `rs1[4:0]`,
`rs2[4:0]`, `imm[31:0]`, and `target[7:0]`. Load uses `rs1` as `base`; Store
uses `rs1` as `base` and `rs2` as `rs`; its immediate is the offset. The opcode
numbers are defined by `trama.testcpu_layout.TESTCPU_OPCODE`. Packing and
unpacking are executable and every public TestCPU fixture is round-trip tested.
The source records now carry this layout instead of zero-width placeholder
records, but the generated asynchronous decode/execute datapath is still a
pending backend step.

## Register Model

TestCPU has 32 architectural registers, numbered `0..31`.

Register `x0` is fixed zero:

- reads from register 0 always return 0
- writes to register 0 are ignored
- the reference and simulator normalize register 0 to 0

All ALU results are normalized to 32-bit unsigned values.

## Memory Model

TestCPU uses the explicit `mem0: MemoryService` model for Load/Store
programs. Memory is a word-addressed architectural state service with 32-bit
words and `UInt<32>` byte addresses. Effective addresses must be 4-byte
aligned and within `0..2^32-1`. Missing memory words read as zero.

Stores update memory only after the explicit commit boundary. A store does not
write the RegFile.

## Sequential Semantics

The sequential reference interpreter executes from `pc = 0` until the PC reaches
the one-past-end halt position:

1. Decode and validate the instruction shape.
2. Read source operands from the current committed register state.
3. Execute the ALU or memory operation.
4. Commit the result immediately in program order.
5. For ALU and Load, write the committed result to `rd`, except that writes to
   `x0` are ignored.
6. For Store, write the committed store value to `mem0` at the effective
   address.
7. For Jump/Beq/Bne, update the reference PC and produce no architectural
   register or memory write.

The TRAMA graph is expected to produce the same final RegFile, MemoryService,
and PC-observable simulation result as this reference interpreter for the same
input fixture, within the limitations of the MVP lowering.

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
- `Jump target`
- `Beq rs1 rs2 target`
- `Bne rs1 rs2 target`

`Load` computes `regs[base] + offset`, validates the effective address, reads
`mem0[address]`, and writes the loaded value to `rd` after commit.

`Store` computes `regs[base] + offset`, validates the effective address, reads
`regs[rs]`, and writes that value to `mem0[address]` after commit.

`Jump` sets the reference PC to `target`.

`Beq` and `Bne` read both source registers from committed architectural state,
compare them, and either set the PC to `target` or advance to the next
instruction.

Branch and jump targets are instruction indices. The valid target range is
`0..len(instrs)`, where `len(instrs)` means the one-past-end halt position.

The packed RTL target has eight bits. The program-driven core stores up to
256 instructions and reaches a nine-bit terminal PC of 256 by falling through
the last slot. The RTL data memory has 256 aligned words in a 1 KiB window.
The [program proof](FORMAL_COMPLETENESS_PLAN.md#program-driven-rtl-induction)
records the comparison assumptions for addresses and targets.

Malformed instructions, unknown opcodes, register IDs outside `0..31`, and
invalid or unaligned effective addresses are rejected by the TestCPU reference
interpreter and by the abstract simulator. Invalid branch targets are rejected
as well.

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

The final writeback node remains the explicit commit boundary. For Load/Store,
the simulator/reference path interprets committed `Store` results as ordered
MemoryService writes. This is documented as an MVP lowering, not as a full
general memory pipeline.

For Branch/Jump fixtures, v2.3 adds a simulator/reference PC model. The model
selects the executed instruction stream, records `pc_trace` and
`branch_decision_trace`, and then feeds the selected stream through the same MVP
token-flow pipeline. This is not yet a hardware instruction fetch or branch
control unit. See [TESTCPU_CONTROL_FLOW.md](TESTCPU_CONTROL_FLOW.md).

For taken branch redirects, v2.4 records bounded flush/rollback traces. The
fall-through wrong-path instruction indices skipped by a forward redirect are
reported as canceled speculative tokens. Canceled tokens cannot commit, and
fixture-level flush directives cannot roll back already committed PCs. See
[ROLLBACK_AND_FLUSH.md](ROLLBACK_AND_FLUSH.md).

TRAMA v2.5 adds a tiny RISC-V-like structured-token layer that maps `ADD`,
`ADDI`, `SUB`, `AND`, `OR`, `XOR`, `LW`, `SW`, `BEQ`, and `BNE` into the
existing TestCPU operations. This is not binary RISC-V decoding and not a full
RISC-V implementation. See [TINY_RISCV_SUBSET.md](TINY_RISCV_SUBSET.md).

## Limitations

TestCPU deliberately excludes:

- interrupts and exceptions
- caches
- out-of-order execution
- cycle-accurate timing or real silicon power estimation
- byte lanes, masks, atomics, MMIO, and cache coherence
- full hardware instruction fetch and branch prediction
- a proven hardware flush network or complete speculation recovery
- binary RISC-V decoding or full RISC-V ISA coverage

The program-driven RTL proof establishes architectural state refinement under
its assumptions. The TNet commit proof establishes cancellation and order in
the single-issue simulator. The global correspondence is tracked in
[COMP-02](PENDING_WORK.md#b-compilador-e-refinamento).

## Future Work

- refinement of hardware flush and rollback across the composed pipeline
- binary encoding for the tiny RISC-V-like subset
- a fuller RISC-V subset
