# TestCPU Control Flow

TRAMA v2.3 adds a small, honest control-flow model to TestCPU. The goal is to
exercise instruction selection, branch decisions, PC traces, and bounded loop
handling without turning TestCPU into a full CPU frontend.

## PC Model

The program counter is an instruction index into the fixture's `instrs` array.
Sequential instructions advance from `pc` to `pc + 1`. `Jump`, `Beq`, and `Bne`
may replace `pc + 1` with an explicit target.

The target range is `0..len(instrs)`. A target equal to `len(instrs)` is the
one-past-end halt position. Targets outside this range are rejected.

## Program Representation

Programs remain structured instruction tokens in JSON fixtures. There is no
binary encoding, instruction fetch service, or branch predictor. TRAMA v2.4
adds bounded flush/rollback traces for forward taken redirects, but does not
yet implement a hardware wrong-path fetch queue.

## Taken And Not-Taken Semantics

- `Jump target` always sets `pc = target`.
- `Beq rs1 rs2 target` sets `pc = target` when `regs[rs1] == regs[rs2]`.
- `Bne rs1 rs2 target` sets `pc = target` when `regs[rs1] != regs[rs2]`.
- Untaken conditional branches advance to `pc + 1`.

Branch operands are read from the current committed `RegFile` state. Branches
and jumps produce an Ack in the MVP pipeline but do not write architectural
registers or memory.

## Max Step Limit

Fixtures may include `max_steps`. The reference interpreter and simulator use
that bound to reject nonterminating control-flow runs. If omitted, the default
bound is conservative for small examples.

## MVP Lowering

The v2.3 lowering keeps the existing TestCPU token-flow pipeline. For fixtures
containing `Jump`, `Beq`, or `Bne`, the simulator/reference PC model first
selects the executed instruction stream, records the PC and branch traces, then
feeds that executed stream through the same asynchronous pipeline.

This is intentionally a simulator/reference-level PC model. HDL generation can
still simulate and synthesize the selected token stream, but v2.3 does not claim
a complete hardware instruction fetch or branch-control unit.

## Flush Interaction

When a forward taken redirect skips fall-through instructions, v2.4 records
those skipped instruction indices as canceled wrong-path tokens in
`canceled_token_trace`. The associated `flush_trace` and `rollback_trace` make
the cancellation explicit. See [ROLLBACK_AND_FLUSH.md](ROLLBACK_AND_FLUSH.md).

## Obligations

- `BRANCH_DECISION_MATCHES_OPERANDS`
- `PC_UPDATES_MATCH_REFERENCE`
- `INVALID_BRANCH_TARGET_REJECTED`
- `MAX_STEPS_PREVENTS_INFINITE_LOOP`

These obligations are checked by the reference interpreter and simulator traces
in v2.3 and are emitted into `properties.sv` as traceable report-only
obligations. Full pipeline-level SVA proof of PC behavior is deferred.

## Limitations

- No branch prediction.
- No hardware speculative branch execution.
- No proven hardware flush network.
- No instruction fetch service.
- No binary instruction encoding.
- No claim of full CPU correctness.

## Future Work

Future work should replace the MVP trace model with explicit graph-level fetch
and flush operators, followed later by a tiny RISC-V-like subset if the smaller
TestCPU steps remain stable.
