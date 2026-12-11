# Comparing three implementations of one stream

Compile [clocked_stream.trama](../examples/clocked_stream.trama) once to select the same TNet for each emitter. The pipeline wraps an eight-bit increment, drops resulting zeros, buffers the remaining words and accumulates them from 251. A named helper forwards to another pure function.

~~~sh
python -m trama compile examples/clocked_stream.trama --sync-rtl --act-chp --simulate examples/clocked_stream.inputs.json -o build/clocked_stream
docker compose run --rm eda python3 scripts/rtl/check_stream_backends.py sync
docker compose run --rm act python3 scripts/rtl/check_stream_backends.py act
~~~

| Artifact | Boundary | What the comparison checks |
| --- | --- | --- |
| `top.sv` | Four-phase bundled-data | The asynchronous graph suite drives the RTL and synthesized Yosys netlist and compares accepted words with TNet. |
| `sync_top.sv` | Ready/valid on the rising clock edge | The same bench checks RTL and Yosys netlist with recurring output stalls. It checks pending data stability, input acceptance, order and output count. Reset is synchronous and active low. |
| `stream.act` | ACT CHP blocking send and receive | The pinned ACT simulator runs a source, the generated process and a sink to quiescence. The checker compares the sink log and requires the source to finish. |
| `bundled.act` | ACT production rules with bundled data | Maelstrom decomposes the CHP and synthesizes a ring implementation. A mixed-level bench drives reset, sends the same words and observes the circuit outputs for 500,000 simulator time units. |

The 14-word [fixture](../examples/clocked_stream.inputs.json) produces `[0, 10, 11, 13, 29, 47, 45, 50, 114, 131]`. In the default asynchronous graph suite the same source also runs across every byte. The alternative emitters accept connected, single-input/output, fixed-width unsigned pipelines of supported map, filter, buffer and scan operators. A request for another topology or expression produces a diagnostic.

The clocked emitter gives every channel its declared FIFO capacity and each explicit buffer its own storage. For a FIFO whose logical queue is q, a valid/ready transfer at the input appends a word, and a valid/ready transfer at the output removes the oldest word. Reset empties q. Each active scan updates its state only on the transfer to the downstream queue. Induction on the accepted prefix gives the same ordered map, filter and scan results as the TNet rules. This argument assumes an eventual drain. The three-bit FIFO at depths one and three has separate PDR proofs against an independent queue model under arbitrary stalls and reset. The depth-three cover run reaches a full stalled queue, simultaneous enqueue/dequeue and reset with data in flight.

~~~sh
docker compose run --rm eda sby -f --prefix build/sync_fifo formal/sync_channel_fifo.sby
~~~

The ACT emitter instantiates CHP communication processes and one-place slots for channel and buffer storage. A behavioral actor can hold a word between receiving and sending it. The comparison observes completed word sequences and allows different times of acceptance.

The ACT command above also runs both Maelstrom synthesis passes and simulates the refined design at production-rule level. Only the bench source and sink use their CHP models. The bench asserts global reset, lets the circuit settle, then releases reset before driving input. The circuit delivered all ten expected words. The checker preserves the circuit log in `build/stream_backends/act/prs.log` and counts its circuit warnings in `comparison.json`. Its pass criterion is agreement at the ports within the observed interval. [Maelstrom synthesis](https://avlsi.csl.yale.edu/act/doku.php?id=tools:chp2prs) · [Mixed-level simulation and reset](https://avlsi.csl.yale.edu/act/doku.php?id=tools:actsim)

The pinned simulator reported 38 interference and 648 weak-interference warnings. The 49 unstable transitions occurred in the increment actor (12), its downstream slot (13) and the accumulator (24). The accumulator also produced two weak-unstable transitions. The checker watches request, acknowledgment and all eight data bits at four boundaries. Each observed request completed its four phases, carried the expected value and held all data bits stable until request fell.

| Watched channel | Handshakes | Minimum ticks from last data change to request |
| --- | ---: | ---: |
| Increment output | 14 | 1,580 |
| Slot after the increment | 14 | 530 |
| Accumulator output | 10 | 2,450 |
| External output | 10 | 530 |

These intervals use ACT's simulation time units and this bench's receiving process. Characterizing the target cells, local delays and physical capture aperture remains necessary for a silicon timing claim.

## Related work and research scope

| Project | Overlap with TRAMA |
| --- | --- |
| Balsa | Compiles a high-level language into asynchronous handshake hardware. [Edwards and Bardsley](https://doi.org/10.1093/comjnl/45.1.12) |
| ACT | Supports asynchronous design from communicating processes to production rules and ASIC tools. [ACT design flow](https://avlsi.csl.yale.edu/act/doku.php?id=asic:start) |
| Dynamatic | Synthesizes dynamically scheduled dataflow hardware with clocked handshake components. [FPGA tutorial paper](https://dynamatic.epfl.ch/papers/FPGA_20_Dynamatic_From_C_C_to_Dynamically_Scheduled_Circuits.pdf) |
| Dahlia | Uses time-sensitive affine types to constrain hardware resource use. [Dahlia project](https://capra.cs.cornell.edu/dahlia/page/about/) |
| CIRCT Handshake | Models FIFO communication, forks, joins, merges and buffers. A materialization pass gives values a single use. [Dialect](https://circt.llvm.org/docs/Dialects/Handshake/) · [Passes](https://circt.llvm.org/docs/Passes/) |

The research question concerns which guarantees survive composition from TRAMA's typed streams and effects through TNet to the chosen implementation. These precedents establish prior art for the individual mechanisms. A claim of academic priority would require a broader systematic review. The programmable TestCPU energy study compares request-edge issue with synchronous enable in a matched design. The clocked stream emitter above supplies an additional comparison target. Its power and a state-of-the-art clock-gated baseline still need separate measurement.
