# TRAMA claims matrix

This is the normative boundary between implemented evidence and future claims.

| Claim | Current evidence | Status | Missing evidence |
|---|---|---|---|
| Source/TNet prototype executes TestCPU | sequential reference, TNet simulation, differential fuzzing | supported | broader language/workloads |
| Request-edge RTL matches arithmetic and load/store fixtures | real Icarus testbench, full register/memory checks, VCD | supported for listed fixtures | global TNet pipeline refinement |
| Program-driven RTL refines the packed TestCPU ISA at request edges | k-induction over PC, termination flag, redirects, 32 registers and both memories, plus a mixed-program VCD | supported under the [program-core assumptions](FORMAL_COMPLETENESS_PLAN.md#program-driven-rtl-induction) | composition with the TNet pipeline and its speculative tokens |
| TNet and program-driven RTL agree at instruction retirement | exact PC, opcode, redirects and register/memory write comparison in three fixtures, with TNet fetch-ID evidence for canceled tokens | supported for the branch, flush and mixed fixtures | proof for arbitrary TNet pipelines and hardware speculation |
| TestCPU TNet commits in fetch order and never commits a canceled fetch | induction over the executed commit-window rules, with arbitrary identity and redirect inputs | supported for every reachable state of the TestCPU simulator's single-issue pipeline | compositional ISA equivalence and hardware speculation |
| The programmable synchronous baseline implements the same packed ISA with stalls | induction over PC, redirects, register file and both memories, plus execution of mapped programs in three issue profiles | supported under the [program-core assumptions](FORMAL_COMPLETENESS_PLAN.md) | independent external baseline review and board validation |
| Generated scalar dataflow refines its TNet transaction semantics | exhaustive byte-level TNet regression and formal data and handshake assertions for filter, fork, maps and join | supported for the published graph | arbitrary graph topologies and the other operators |
| Generated deterministic asynchronous graphs preserve completed output traces | compositional sequence argument, actual RTL and Yosys netlist observations, and event-model proof for an elastic stage | supported for the [stated operators and assumptions](ASYNC_BACKEND_REFINEMENT.md) | scheduling and capacity refinement, shared services and the full TestCPU |
| The transactional merge retains its selection, and a buffered fair merge preserves order per input with at most three words outstanding | PDR and reachability for all three policies locally and for the fair merge with three depth-one FIFOs | supported in the [digital event models](ASYNC_BACKEND_REFINEMENT.md#executed-evidence) | arbitrary graph composition and physical arbitration |
| Generated and hand-written RTL can be routed | bundled-data scalar circuit and TestCPU request core have GDS, extracted interconnect and routed netlists | supported for these layouts | remaining generated operators and physical constraints |
| A generated reconvergent fork/merge delivers two ordered copies of each byte and drains when its environment cooperates | exact BDD reachability on all three emitted policy variants and cover traces after stalls | supported under the [digital event contract](ASYNC_BACKEND_REFINEMENT.md) | arbitrary graphs and physical timing |
| A 32-bit two-slot elastic FIFO passes independent layout checks | zero DRC items on compact Nangate45 and Sky130HD layouts, matching extracted and schematic netlists in Sky130HD | supported for the [two layouts](tooling/OPENROAD_EDA.md#depth-two-fifo-layout-verification) | local timing closure and hardware measurements |
| The mapped set/reset FIFO preserves stalled words and resumes after reset in the routed simulation | 256 words per condition, three receiver stalls, SDF minimum and maximum delays, followed by reset with pending data | supported for the [32-bit, two-slot Nangate45 test](tooling/OPENROAD_EDA.md#timed-fifo-backpressure-and-reset) | sequential timing checks, PVT coverage and hardware calibration |
| The routed merge preserves the selected producer and its data during a stall | 54 extracted-delay cases, all policies, nine relative arrival times and DRC on each layout | supported for the [three compact Nangate45 layouts](tooling/OPENROAD_EDA.md#contention-between-two-producers) | characterized analog mutual exclusion and other PVT conditions |
| Buffer, arbiter and service area account for a complete generated pipeline | hierarchy-preserving Nangate45 cell mapping sums to the full design, with independent flat mapping and compilation measurements | supported for the [two-producer counter pipeline](tooling/OPENROAD_EDA.md#area-of-complete-designs) | transfer to other topologies and technologies |
| Local bounded protocol properties hold | pinned Docker formal runs local harnesses with no failed assertions | supported locally/bounded | end-to-end refinement and liveness |
| Full TestCPU correctness is proven | report-only obligations remain | not supported | FORM-02 through FORM-07 |
| Bundled-data timing holds for the routed scalar circuit | extracted Nangate45 STA, SDF simulation over 256 words, and separate Sky130HD DRC/LVS | supported for the tested circuit and corners | general asynchronous timing and metastability |
| Gated issue affects energy in a matched implementation | OpenSTA Liberty and VCD power with routed Nangate45 parasitics at three issue rates, including on complete programmable CPUs | estimated for the [matched CPU workload](tooling/OPENROAD_EDA.md#matched-programmable-asics) | hardware calibration, switching glitches and replicated ASIC statistics |
| TRAMA uses less energy or is better than current methods | comparison matrix rejects incompatible metrics | not supported | full matched CPU study and evaluation protocol guardrails |
| Silicon-ready or production-ready | no tapeout or physical prototype | not supported | full physical validation and measured hardware |

The machine-readable verdict is `build/testcpu_comparison.json`. If it says
`inconclusive_physical_comparison`, no cell-count ratio, abstract energy ratio,
or VCD-toggle ratio may be presented as superiority.

The separately scoped [OpenROAD experiment](tooling/OPENROAD_EDA.md) produces
`build/openroad/evidence.json`.
| A tree of independent sources, positive-capacity FIFOs and binary merges preserves per-source order | constructive TNet schedule for any completed output shuffle, plus RTL and netlist replay of a four-source trace | supported under the [digital transfer assumptions](ASYNC_BACKEND_REFINEMENT.md#trees-of-independent-producers) | forks with shared inputs, services and relative external arrival times |
