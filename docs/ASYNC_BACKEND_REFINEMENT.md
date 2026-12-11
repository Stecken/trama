# Refinement of the generated asynchronous backend

## Observable contract

The fixture driver presents source words in order, follows the four-phase
request and acknowledgment protocol, and stalls output receivers independently.
The checker compares the words actually accepted at the generated DUT ports
with the TNet output sequences. The same driver can run against the Yosys
netlist. The zero-delay comparison samples after the data cone settles, checks
stability before acknowledgment, and has watchdogs in simulation time and
wall-clock time. A regression changes a generated arithmetic operation and
requires the checker to reject the resulting output trace.

The TestCPU request-stream driver packs the fixture instructions in original
order. It observes acknowledgments, all 32 registers, and all 256 aligned
memory words in the RTL. The architectural state comparison uses TNet output
and state in Python. Control-flow programs use the separate programmable-core
retirement comparison, which checks PC, opcode, register and memory writes, and
redirections. The request stream has a fixed 1 KiB memory window.

## Compositional argument

Consider a finite run of an acyclic graph of the implemented operators. The
environment follows the four-phase contract, starts channels in their return-to-zero
state, and presents representable payloads. Assume the execution completes and
local bundled-data constraints make the accepted payload valid. Project each
edge to the sequence of words accepted on it. For a single-client Counter,
the initialization input is stable during the reset epoch until the first
transaction is accepted.

1. A scalar map gives one output for each input, with the same order and the
   declared result width. A filter admits the same subsequence as its predicate.
   Route sends each input to one destination according to the same predicate.
   Drop contributes the empty sequence. Unsigned maps support expressions composed
   of `+`, `-`, `*`, `&`, `|`, `^`, the input, and representable integer literals.
   Induction over the expression gives the same low bits in TNet and RTL because
   every supported operator preserves equality modulo the declared width.
2. A fork sends one copy to each arm. Its acknowledgment advances once both
   consumers have advanced. It returns low once both acknowledge signals are
   low. A rendezvous raises request after all input words are present and
   keeps the request high until all input producers release it, so each
   output tuple contains the next member of each stream in declared port order.
3. Each elastic stage owns either zero or one word at transaction boundaries.
   An accepted input records its data and sets the receive phase opposite the
   send phase. A consume event copies the receive phase into the send phase,
   releasing the slot. A cascade preserves the FIFO order and has one slot per
   stage. Delay seeds the initial slot with its declared word.
4. Scan, bounded feedback, and the Counter update their state once per accepted
   input. Starting with equal initial state, their fixed-width recurrence gives
   the same output and state at the next boundary. Window and reduce consume
   groups of the declared size. The group publishes one result only after its
   final member has been stored. Unsigned arithmetic on a scalar backend
   operation is modulo the declared width.

Induct on the number of completed transactions at each actor to obtain these
local sequence relations. Then induct in topological order from the external
inputs to the outputs. With each incoming sequence equal, the next actor
produces the same sequence as TNet. This establishes functional trace equality
for the deterministic fragment under the stated completion and timing contract.
Buffer capacities and backpressure still affect which executions can complete.

The local merge relation separates arbitration from transfer. The merge
reserves one available input according to the TNet policy when its output
transaction opens. The consumer's acknowledgment propagates to that input
only. The reservation persists through return to zero, so a later request
cannot replace it. For `Fair`, an accepted transfer gives the next preference
to the other port. This relation matches TNet's selection rule at the point
of reservation. A global proof must still establish when each channel's head
word becomes visible and when each output has room to accept a transfer.
Physical arbitration of concurrent requests needs a characterized
mutual-exclusion element.

In the directed test, a fair merge reserves a lone right request. The left
request arrives before the consumer acknowledges, and the right word is still
transferred first. Scheduling a fresh TNet choice at acknowledgment would see
both requests and choose the left word. A composition has to account for the
earlier reservation and its downstream capacity.

## Executed evidence

- `scripts/check_async_graph_refinement.py` generates reproducible graph and
  fixture cases. It requires both RTL and synthesized-netlist comparisons.
  Its compound arithmetic and bitwise map case covers all 256 input words.
  The report and per-case transaction logs are in
  `build/async_graph_refinement`.
- `scripts/run_transactional_async_rtl.sh` drives the elastic FIFO to capacity,
  verifies backpressure and order, checks reset with words pending, and tests
  skew between fork and rendezvous handshake phases and a late merge contender.
- `formal/async_elastic_stage.sby` proves one empty-start stage's safety with
  ABC PDR and covers repeated delivery and full-buffer blocking. It uses the
  same RTL assignment rules with local events separated into solver microsteps.
  The harness gives transitions time to settle between arbitrary legal
  environment decisions. This proof models digital event order and excludes
  physical timing, analog metastability, and delay hazards.
- `formal/async_merge2_transactional.sby` proves that the 8-bit event model of
  the generated merge follows an independent reservation contract for
  `PriorityLeft`, `PriorityRight`, and `Fair`, with arbitrary producer and
  consumer stalls. ABC PDR proves request, acknowledgment, and payload equality
  at settled observations. Boolector reaches a fresh tie, a late contender,
  and the return phase under all three policies. The environment follows the
  four-phase protocol after initial reset and changes only between settled
  observations.
- `formal/async_merge_fifo.sby` composes a depth-one FIFO on each side of a
  fair merge, with two input FIFOs and one output FIFO. PDR proves that every
  output offer matches the oldest accepted word of its tagged input and that
  at most three accepted words are outstanding. The harness covers saturation
  and draining after transfers from both inputs. It checks one arbitrary
  payload bit and the source tag. Request, acknowledgment, and selection are
  independent of payload bits, so projecting a wider word onto any payload
  bit and its tag preserves the handshake trace and would expose a mismatch
  in that bit.
- `formal/scalar_dataflow.sby` proves the generated scalar composition. The
  [OpenROAD workflow](tooling/OPENROAD_EDA.md) records extracted timing and
  layout checks for that circuit.

The full compiler claim still needs arbitrary data functions, shared effect
services, global scheduling and capacity refinement, TestCPU composition across
all programs, and delay closure for the stateful components.
