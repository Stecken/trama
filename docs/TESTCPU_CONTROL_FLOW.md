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

Programs use structured instruction tokens in JSON fixtures and packed words
in the program-driven RTL. The simulator fetches by PC with one sequential
instruction of lookahead. A redirect discards that token if it is queued.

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

The lowering keeps the existing TestCPU token-flow pipeline. During simulation,
the execute stage decides branches from the operands that it read through the
graph. Commit checks PC and instruction order. The RegFile writeback firing
retires the instruction, advances the architectural PC and redirects fetch
when needed. Decode waits for the previous instruction to retire, so a queued
fall-through token can be removed before it reaches decode or commit.

The sequential interpreter runs independently to check the observed PC trace
and final state. The program-driven RTL fixture runner records the PC, opcode,
redirect count and register or memory effects at retirement for comparison with
the simulator.

## Flush Interaction

`canceled_token_trace` lists the instruction indices skipped by a forward
redirect. `pipeline_canceled_token_trace` records each queued token actually
removed, including the fall-through prefetch of a backward branch. See
[Rollback and Flush](ROLLBACK_AND_FLUSH.md).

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
- Fetch in TNet is a simulator-level model with one token of lookahead.
- No claim of full CPU correctness.

## Future Work

Future work should model fetch and flush as explicit graph operators and prove
their composition with the commit boundary.
