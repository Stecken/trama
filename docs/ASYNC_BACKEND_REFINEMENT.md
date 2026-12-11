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

```mermaid
sequenceDiagram
    participant P as Producer
    participant C as Consumer
    P->>C: Present a word and raise req
    Note over P,C: While ack is low, the producer holds the offer
    C->>P: Accept the word and raise ack
    P->>C: Lower req
    C->>P: Lower ack
```

After both signals return low, the next word can use the channel. The
physical implementation also has to satisfy the bundled-data timing
contract so the payload is valid when the consumer accepts it.

For a graph with a merge, the simulator's usual firing order supplies the
first candidate trace. If the observed trace differs, the checker can search
the TNet for a complete schedule. Each step fires one enabled
actor by the simulator's own rules, including queue capacities, atomic forks,
and the declared merge policy. An output must extend the observed prefix at
that port. A witness consumes every fixture input, empties the queues and actor
storage, and matches each output in full. The RTL and netlist JSON reports
record the witness as an ordered list of actor IDs. Exhausting all possible
schedules rejects the trace. Reaching the 4,096-state search limit leaves the
comparison incomplete and causes required validation to fail. This comparison
uses payload order at each port and abstracts the relative timing of external
inputs. The search supports explicit `Counter.inc` services and requires the
same complete schedule to reproduce both the payloads and every final counter
value, including wraparound. Register files and memory services use the
separate TestCPU checks.

The TestCPU request-stream driver packs the fixture instructions in original
order. It observes acknowledgments, all 32 registers, and all 256 aligned
memory words in the RTL. The architectural state comparison uses TNet output
and state in Python. Control-flow programs use the separate programmable-core
retirement comparison, which checks PC, opcode, register and memory writes, and
redirections. The request stream has a fixed 1 KiB memory window.

## Compositional argument

For a connected, stateless pipeline of supported unsigned maps and filters,
the [SAT checker](../scripts/formal/check_scalar_stream_relation.py) derives a
truth table by executing one complete TNet transaction for each input word.
It checks the request, acknowledgment and offered payload against both the
emitted RTL and the flattened Yosys netlist. A retained word forwards the
request and receives downstream acknowledgment. A dropped word acknowledges
its input request locally. Each retained output carries the TNet result.
Settled ports have no memory in this fragment, so applying the checked
relation successively covers any finite sequence of completed transactions.
External protocol compliance and settled data at capture are premises.

~~~sh
docker compose run --rm eda python3 scripts/formal/check_scalar_stream_relation.py examples/scalar_composition.trama
~~~

The [example](../examples/scalar_composition.trama) retains 192 of 256 words.
SAT checks all four request/acknowledgment combinations for each byte.
The checker accepts widths one through eight and rejects stateful operators.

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
   A direct `map(name)` can use the body of a declared unary pure function on
   `UInt<W>` with the same-width arithmetic result or a supported comparison
   returning `Bool`. Either side of a comparison may be an unsigned arithmetic
   expression. Both operands wrap to the declared width before comparison in
   `map`, `filter` and `route`. A named pure predicate can also drive the last
   two operators. Named calls keep their declared name in TNet metadata.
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
   operation is modulo the declared width. The update in scan, bounded
   feedback and reduce may combine both parameters and constants using the
   same arithmetic and bitwise operators as a map. Reduce seeds each group
   from its first input, including groups of size one.

### Consecutive calls to one counter

A chain of `k` adjacent `Counter.inc` nodes may share one physical accumulator.
Every internal response has exactly one consumer, the next increment, and no
other call can access this instance. A legal TNet schedule takes one input
`x`, fires the calls consecutively, and delivers the last response before
starting the next input. Starting from state `s`, the first call returns
`s + x` modulo 2³². Each later call adds the previous response to that same
state, doubling it modulo 2³². Induction on the call count gives the RTL result
`(s + x) << (k - 1)` truncated to 32 bits, including zero for `k >= 33`.
The final response is the stored state for the next input. Induction on
accepted inputs therefore supplies a TNet schedule for every completed RTL
prefix of this isolated chain. Other legal TNet schedules can interleave
the calls differently. The fixture checker reconstructs an actual firing
sequence when interleaving changes the result. Regressions include two,
three, and 33 calls, overflow, and a merge feeding a counter. Parallel
writers to a counter still fail the effect checker.

### Deterministic graph composition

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

### Trees of independent producers

Consider a finite tree with independent sources at its leaves, binary merges,
optional empty FIFOs of positive capacity, and one output. Give every input
word a conceptual source and position. FIFO transfer preserves both. Each
merge takes one reserved head and acknowledges exactly that input. Induction
from leaves to root therefore gives a shuffle of the source sequences which
preserves the order of each source, for every completed digital execution
satisfying the local transfer contracts.

Conversely, construct a TNet witness for any such shuffle by admitting the
next word only at its indicated source. Fire every actor along its unique
path to the root, storing then forwarding at each buffer. At every merge
exactly one input is present. Each target channel has room because there is
only one word in flight. After output acceptance every channel and buffer is
empty again. Induction on output length gives a witness for any finite
length, tree depth, positive capacity or combination of the three policies.
This proof compares per-port sequences, with input arrival times abstracted.

The checker constructs and replays this schedule using the production actor
rules. When equal payloads obscure provenance, it first tries a matching
source head. If that assignment blocks, it searches vectors of consumed
prefix lengths at the leaves. An edge consumes the next equal target word
from one matching leaf. Induction on the prefix length gives exactly the
possible shuffle assignments. Each complete assignment replays through the
real actors. Exhaustion rules out that trace, while hitting the budget leaves
the verdict open. This construction also works when several producers carry
identical words. A regression replays over 4,096 firings and rejects a swap within
one producer. The RTL and synthesized four-source case checks 256 words
through all three policies.

In the directed test, a fair merge reserves a lone right request. The left
request arrives before the consumer acknowledges, and the right word is still
transferred first. Scheduling a fresh TNet choice at acknowledgment would see
both requests and choose the left word. A composition has to account for the
earlier reservation and its downstream capacity.

The generated binary merge now has an elastic FIFO on each incident TNet
channel, sized from the edge's capacity. Two adjacent merges share the FIFO
on their common channel. Without independent storage on both arms of a
reconvergent fork, the fork can wait for both acknowledgments while the
arbiter holds its first grant. In the regression the old circuit emitted
one word and then hit the handshake watchdog. The buffered circuit completes
the same fixture at both RTL and netlist level.

## Executed evidence

- `scripts/rtl/check_async_graph_refinement.py` generates reproducible graph and
  fixture cases. It requires both RTL and synthesized-netlist comparisons.
  It exercises independent inputs and reconvergent forks under all three
  merge policies, plus two adjacent merges. The compound and named scalar
  map cases each cover all 256 input words.
  The report and per-case transaction logs are in
  `build/async_graph_refinement`.
- `scripts/rtl/run_transactional_async_rtl.sh` drives the elastic FIFO to capacity,
  verifies backpressure and order, checks reset with words pending, and tests
  skew between fork and rendezvous handshake phases and a late merge contender.
- `formal/async_elastic_stage.sby` proves one empty-start stage's safety with
  ABC PDR and covers repeated delivery and full-buffer blocking. It uses the
  same RTL assignment rules with local events separated into solver microsteps.
  The harness gives transitions time to settle between arbitrary legal
  environment decisions. This proof models digital event order and excludes
  physical timing, analog metastability, and delay hazards.
  Its `prove_sr` and `cover_sr` tasks also model the two feedback gates of the
  ASIC set/reset implementation as separate event steps. The [routed FIFO
  experiment](tooling/OPENROAD_EDA.md#timed-fifo-backpressure-and-reset)
  checks timing-dependent behavior on the two-slot Nangate45 layout.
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
- `formal/async_recurrence.sby` checks the storage instantiated for scan,
  feedback limited to four updates, and reductions of size one and three.
  A symbolic bit stands for each raw input and each result of the pure
  update function. At every accepted input the proof checks the previous
  accumulator, and at every offered output it checks the expected result.
  The control is independent of data, so checking any result bit covers
  every bit of the word. The environment allows arbitrary stalls between
  settled four-phase observations following reset. Four PDR proofs and nine
  cover witnesses check output order, stalled offers and exhaustion of the
  feedback limit. Separate RTL and netlist comparisons exercise the compiled
  arithmetic on all 256 byte inputs for scan, feedback and reduce.

For the direct byte-wide fork feeding both inputs of one merge, TNet's two
depth-one arm queues force both copies of one word to leave the arms before
the next fork can fire. The observable sequence is therefore two copies of
each input, in input order. The following checks use the top-level RTL emitted
for each of the three policies.

```sh
docker compose run --rm eda python3 scripts/rtl/check_async_graph_refinement.py
docker compose run --rm eda python3 scripts/formal/check_fork_merge_formal.py
```

The harness starts in reset, lets the producer and consumer stall independently
and gives the digital event model eight microsteps between environment choices.
It stores two copies of an arbitrary bit of every offered byte and checks that
bit on every output offer. A stalled offer must persist. From any reachable
state the environment may stop issuing and finish each remaining handshake at
its first opportunity. The bounded progress assertion then forces delivery of
each outstanding copy and return to idle. ABC's BDD reachability check reaches
a fixed point for all three policies. Boolector also reaches backlog and a
complete drain following a stall and at least four deliveries. The proof
covers arbitrary finite input prefixes and abstracts analog arbitration and
cell delays.

The full compiler claim still needs arbitrary data functions, shared effect
services, global scheduling and capacity refinement, TestCPU composition across
all programs, and delay closure for the stateful components.
