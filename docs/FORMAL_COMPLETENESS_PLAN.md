# Formal Completeness Plan

TRAMA v2.10 responds to a stricter verification goal: before moving into Path C,
the project should make the path toward a complete formal proof explicit and
reduce duplication in the formal infrastructure.

TRAMA v2.11 builds on this by closing the local effect/service placeholders
that can be checked with a bounded harness. That improves required coverage but
does not complete the full CPU proof.

This document is deliberately conservative. TRAMA does not yet have a complete
formal proof of TestCPU or any richer CPU-like design. Current evidence remains:

- static graph invariants
- bounded local primitive checks
- bounded state-service checks
- bounded commit-discipline checks
- bounded pipeline invariant checks
- inductive architectural refinement of the program-driven RTL core
- simulation/reference matching
- HDL/TNet observable equivalence when HDL simulators are available
- synthesis sanity checking when Yosys is available

## Program-driven RTL induction

The SymbiYosys proof instantiates the shipped `testcpu_program_core`. An independent
instruction-step model decodes the packed word at its reference PC, computes
the next PC and redirect count, and updates its own 32 registers. The proof
checks `done` and the architectural state at each request edge. The reference
projects the initial instruction and data arrays from the implementation and
uses its own fetch and load addresses. Two fixed, arbitrary probes check the
next contents of every instruction and data word against the reference write
and preservation rules. Reset clears control and registers while retaining the
data memory, and additional requests after `done` leave the architectural state
unchanged.

The program length is stable and ranges from 0 through 256 instructions, and
the programming port is used only during reset. The model samples discrete
request and programming edges on the same formal clock. The machine uses
32-bit operands, 256 data words addressed by bits 9 through 2 of the effective
byte address, and a 16-bit redirect counter. The counter records each taken
non-fallthrough transfer modulo 65,536, including redirects at the last
instruction. Checked behavior covers the packed RTL ISA. Connecting it to the
source reference also requires encodable targets and in-range aligned data
addresses. Termination, physical timing, and speculative token transitions in
the TNet graph remain open.

The synchronous variant of `testcpu_program_pair` is checked against the
same independent ISA reference. The formal clock advances by half a cycle
per solver step. The environment chooses the issue enable on every cycle.
The reference samples it on the falling edge and checks the state at the
rising edge, including stalls. The proof includes the invariant that x0 is
always zero after reset. Cover traces reach a nonzero store followed by a
stall and resumed issue, a dependent load and branch that skips a store,
and the end of a 256-instruction image. Use
`bash scripts/formal/run_testcpu_program_formal.sh` inside the EDA container for
the instruction-step core and the two programmable issue variants.

The same ISA proof checks the wrapper that gates the execution clock. Its
environment permits arbitrary issue and changes reset on falling source
edges, giving reset time to settle before a possible issue edge. Removing
that separation admits a digital trace where reset suppresses a gated edge
and the memory write expected for that edge does not occur. The
`gated_reset_collision` task reproduces this case at solver step 5.
Both programmable variants have three workload cover traces each, in
addition to that boundary case and the two original request-core traces.

Architectural PC 256 is the end position of a full instruction store. The
8-bit debug port continues to expose the low bits, with `done` indicating
termination. A branch from address 255 to target 0 is a redirect.

The pinned EDA image runs the induction and a separate reachability check. Its
VCD shows a nonzero `Store`, a `Load` of the same word, a dependent branch that
skips a `Store`, and an extra request after halt. A separate cover reaches PC
256 by falling through from address 255 in a full program.

```sh
docker compose run --rm eda bash scripts/formal/run_testcpu_program_formal.sh
```

The reproduction manifest records the two `PASS` markers and the witness VCD.

## TNet retirement comparison

The TNet simulator fetches from its own PC and resolves control flow using the
operands read by the graph. A taken redirect removes any pending sequential
prefetch. Commit and writeback are correlated by fetch ID, which stays unique
when a loop returns to a previously canceled PC.

`tnet_rtl_refinement.json` compares branch, flush and mixed-memory fixtures
against the RTL retirement trace. The comparison checks the PC before and
after each step, opcode, cumulative redirects, and the destination and value
of register and memory writes. The mixed fixture issues two wrong-path store
prefetches in TNet and confirms that neither reaches commit. This provides
differential evidence for the observed retirements and cancellation events.

## TNet commit and cancellation induction

The TestCPU simulator uses `CommitWindow` for instruction admission, commit,
and retirement. Each fetch is newer than the retained fetch high-water mark.
Only the oldest live ID can commit, and a committed instruction stays at the
head until writeback retires it. Sequential retirement promotes the next
fetch. A redirect revokes that fetch ID before the next simulator firing and
removes its token from the pipeline. A later fetch of the same PC has a fresh
ID. The simulator also checks the architectural PC and sequence at commit and
requires the authorized committed ID for register and memory writeback.

`scripts/formal/check_testcpu_commit_induction.py` calls those production transition
methods. Its invariant relates the live IDs, last fetched ID, last committed
ID, and an arbitrary watched ID. A watched ID that has been canceled cannot
be live. A committed head equals the last committed ID, and every uncommitted
live ID is newer. The checker verifies the empty initial window and preservation
under each fetch, commit, sequential retirement, and redirect retirement. It
also checks that each transition is enabled for the qualifying requests.

The methods compare and copy IDs. An order-preserving renaming of the six
possible unknown IDs preserves every decision and successor. The checker
audits the transition syntax for this restriction and enumerates representatives
of all orders and equality patterns, keeping the empty sentinel and Python
truth values fixed. This is induction over an order abstraction with unbounded
natural-number IDs and no execution-depth limit. Allowing arbitrary request IDs
and redirect decisions covers the projections of all reachable TestCPU scheduler
states, including repeated PCs and backpressure. The theorem covers the
single-issue simulator with one prefetch slot. ISA equivalence between TNet
and RTL for arbitrary programs remains a separate obligation.

```sh
python3 scripts/formal/check_testcpu_commit_induction.py
```

The reproduction publishes `build/testcpu_tnet_commit_proof.json`.

## Generated scalar dataflow and unit-rate progress

The generated scalar example has a filter followed by two maps between a
fork and its matching join. An exhaustive TNet regression and an RTL proof
use the same specification over all 8-bit inputs. The transaction argument
and extracted timing are described in the
[OpenROAD workflow](tooling/OPENROAD_EDA.md#generated-bundled-data-circuit).

For closed, connected, unit-rate marked graphs, FIFO capacity contributes a
reverse edge of free-space credits and every fire consumes and produces one
mark per incident edge. Every directed cycle must carry an initial mark. With
that condition, a chain of blocked input edges cannot close into an empty
cycle. Bounded token differences connect the firing counts of neighboring
transitions, so every infinite execution fires all transitions infinitely
often. The [operational semantics](OPERATIONAL_SEMANTICS.md) gives the
hypotheses and the executable check. This result and the local fair-merge
proof use different progress assumptions.

## Composition at TestCPU retirement

For the linear TestCPU graph, project the simulator just after writeback to
`(PC, registers, memory)`. Intermediate queue and operator firings leave this
projection unchanged. Let the starting projection agree with the sequential
fixture interpreter. The commit-window invariant grants execution to the
oldest live instruction at the current PC. Operand read waits for earlier
writebacks, and younger prefetched instructions wait at decode. The executing
instruction therefore reads the registers and memory of the current
projection. In `simulator.py`, operand read and execute apply the reference
instruction rules, and register writeback applies the reference result update.
The `Store` case writes the same validated address and value to `mem0`. The
branch case uses the operands read by that instruction to compute its PC
transition, and redirect removes the younger prefetch before it can retire.
There is one architectural step per successful writeback. Induction on these
steps links the TNet projection to the reference state for every executed
prefix of the linear TestCPU graph.

For a program in the RTL proof domain, encode those instructions in instruction
memory and map each admitted byte address to its unique word index. Initialize
the register state and all observable memory words to the corresponding values.
Under these conditions the independently checked RTL step has the same
arithmetic and register effects, memory word update, and next PC as the
sequential transition. The RTL redirect count is the number of executed PCs
whose successor differs from fallthrough, modulo 65,536. Induction on the
common architectural steps composes the TNet argument with the program-core
proof. The correspondence argument is for this lowering and assumes the
program reaches each compared retirement. Equivalence for other TNet graphs,
timing between those steps, and liveness remain separate proof obligations.

## What Complete Formal Proof Means

A complete TestCPU formal proof would require all of the following:

- every required semantic obligation is checked, with no placeholder or
  unsupported required obligations
- no obligation needed for the claim remains report-only
- every checked assertion passes under the selected formal toolchain
- RegFile and MemoryService models are tied to the architectural state used by
  the pipeline proof
- decode, operand read, execute, commit, writeback, memory access, control flow,
  and flush/rollback are checked in one coherent proof story
- final architectural state is proven equivalent to a formal reference model,
  not only compared by simulation
- assumptions are explicit, minimal, and audited
- liveness/fairness claims are either proven under a valid fairness model or
  excluded from the claim
- tool failures remain failed, not skipped or incomplete

## Current Status

The generated graph report records a `formal_completeness` object in `formal.json`.

The generated TestCPU graph report uses this claim when it still has
unproven obligations.

```json
{
  "status": "not_complete",
  "claim": "bounded_local_formal_only"
}
```

The program-driven RTL induction, TNet commit induction, and elastic-stage
event proof have their own scopes and artifacts. See the
[claims matrix](CLAIMS_MATRIX.md) for each attested property.

## Refactor In v2.10

The formal flow now separates reusable coverage/completeness logic into
`trama/formal_metrics.py`.

That module owns:

- formal obligation coverage metrics
- harness-family metrics
- service/commit/pipeline checked ratios
- complete-proof criteria
- the conservative proof claim summary

`trama/formal.py` still owns tool discovery, artifact generation, command
execution, transcript parsing, and harness rendering. This keeps existing CLI
behavior stable while making the verification bookkeeping easier to test.

## Remaining Proof Work

The next verification work should focus on proof architecture rather than more
report text:

1. Mechanize the architectural correspondence across the remaining TNet
   operators and graph topologies.
2. Extend the composition to implementation timing and explicit backpressure
   assumptions where those affect the claimed observables.
3. Extend the progress proof to variable-rate operators and open graphs with
   explicit environment assumptions.
4. Remove or prove report-only obligations one family at a time.

## Remaining claim boundaries

Full CPU correctness, progress beyond the audited graph and environment
assumptions, general timing closure, silicon behavior, and calibrated energy
remain open. The [claims matrix](CLAIMS_MATRIX.md) describes the narrower
properties supported by the current artifacts.
