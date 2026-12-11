# TRAMA work catalog

An item is complete when its implementation, tests and reproducible evidence meet the stated criterion. Each result below names the scope in which it holds. The [claims matrix](CLAIMS_MATRIX.md) links the published claims to their evidence.

## Open items

Of the previous nine open items, EVAL-01, EVAL-05 and EVAL-06 met their criteria for the published experiments. Six remain.

| Item | Evidence still needed |
| --- | --- |
| COMP-02 | Relate reservations and channel capacities to TNet schedules for general graphs, including shared effects. |
| COMP-03 | Synthesize the functions and services that still use symbolic behavior, and close timing on stateful blocks. |
| PHY-02 | Characterize physical arbitration and measure reset and synchronization on real interfaces. |
| PHY-05 | Repair the TestCPU antenna violations, check the layout in a flow that supplies LVS and validate a prototype. |
| EVAL-02 | Calibrate energy estimates against measurements of a corresponding physical implementation. |
| EVAL-03 | Measure latency with physical delays, sustainable throughput, peak power and variation across physical implementations. |

Compiler tests, formal proofs, simulation and layout checks run without a board. An FPGA can validate the FPGA implementation. Calibrating the Nangate45 energy estimates requires a reference compatible with the modeled circuit and technology.

### Evidence added after the design review

- **COMP-02.** A SAT checker proves the settled port relation of a supported stateless UInt pipeline against its complete TNet truth table, before and after synthesis. Independent merge trees with identical input heads now use an exact prefix-state relation within a stated search budget. The accepted assignment replays through the TNet actors. General networks with reconvergent forks and shared effects still need composition rules. [Refinement argument](ASYNC_BACKEND_REFINEMENT.md#compositional-argument)
- **COMP-03.** The asynchronous backend lowers chains of forwarding unary UInt helpers. Clocked ready/valid RTL and ACT implement the same linear map/filter/buffer/scan fragment. The ACT behavioral model and the synthesized production rules deliver the expected output words. The production-rule simulator reports internal interference and unstable transitions that still require investigation. [Backend comparison](STREAM_BACKENDS.md)
- **PHY-02 and PHY-05.** A fast-cell corner exposed a request path that missed its 5 ns target. A guardbanded scalar layout passes the same timing constraints across three Sky130HD libraries, plus independent DRC and LVS. Transistor-level arbitration and the programmable CPU antenna violations remain open. [Post-route results](tooling/OPENROAD_EDA.md#three-sky130hd-cell-corners)
- **EVAL-03.** Extracted clock-to-PC timing covers eight outputs on both programmable CPUs. Workload-dependent physical latency distributions, sustainable throughput and peak power remain open. [PC visibility](tooling/OPENROAD_EDA.md#routed-programmable-pc-visibility)
- **EVAL-02.** The routed energy estimates still need an independent physical reference. Neither the new clocked pipeline nor the ACT CHP comparison supplies a power measurement.

## How to read the catalog

P0 items block a central claim or reliable reproduction. P1 items support a scientific evaluation. P2 items extend scope. **Code** covers missing behavior or tooling, **Proof** covers the argument for the stated domain, **Experiment** requires measurement against a reference, and **Documentation** specifies assumptions, limits or procedures.

## A. Foundations and language

| ID | Priority | Work | Status and evidence | Completion criterion |
| --- | --- | --- | --- | --- |
| SEM-01 | P0 | Proof | **Complete for the finite executable core.** The [operational semantics](OPERATIONAL_SEMANTICS.md) and [core model](../trama/core_semantics.py) specify transitions, FIFO capacity, backpressure, effects and services, with derived invariants. An unbounded mechanized proof remains future work. | Executable mathematical specification with derived theorems or invariants. |
| SEM-02 | P0 | Proof | **Complete for the core transition rules.** Induction on each firing preserves types and global root balance in arbitrary graphs of these rules, including cyclic graphs. Executable judgments cover the core operators. Mechanized correspondence with every compiler and simulator operator remains open. | Type preservation and linear safety for the supported core, including fork, drop, merge and filter. |
| SEM-03 | P1 | Proof | **Complete for finished runs of the acyclic core.** Topological induction gives output order and service state for fixed merge choices and an ordered queue per service. Executable counterexamples show how arrival order changes the result under each of PriorityLeft, PriorityRight and Fair. | Theorem stating merge and arbitration assumptions, with counterexamples. |
| LANG-01 | P1 | Code | **Complete for the current language.** Positive and negative cases cover finite operators, pure and explicit effects, service arity, committed values and linear capacities. PHY-01 covers physical protocol timing. | Tests accept valid programs and reject unsound uses. |
| LANG-02 | P1 | Code | **Complete for finite programs.** Feedback, delay, scan, reduce, window, route and bounded recursion have semantics, lowering, invariants and tests. Feedback requires a positive limit. `iterate` unrolls 0–256 times at compile time. | Semantics, lowering, invariants and tests for each operator. |
| LANG-03 | P2 | Code | **Complete for supported source programs.** The front end checks positive integer widths and tuple element types, recognizes `SInt` and checks that write fields come from the same `Committed<ExecResult>`. Tests assert stable diagnostics and compile and simulate the mixed TestCPU through `trama compile`. | Stable errors and larger source examples that compile. |

## B. Compiler and refinement

| ID | Priority | Work | Status and evidence | Completion criterion |
| --- | --- | --- | --- | --- |
| COMP-01 | P0 | Proof | **Complete for the auditable finite linear core.** An independent reference, 200 random pipelines and structural induction certificates check the linear lowering rules and detect a mutated lowering. Fork, route and merge have separate deterministic tests. A proof-assistant kernel remains an extension. | Core refinement proof and automated differential tests. |
| COMP-02 | P0 | Proof | **Open.** Observations at DUT ports detect altered datapaths. The [backend argument](ASYNC_BACKEND_REFINEMENT.md) covers deterministic composition, FIFO and merge event models, Yosys netlists and replayable schedules for merges and chained Counter responses and final state. Independent merge trees admit a constructive schedule at any depth and positive capacity under the digital contract. Exact reachability proves ordered duplication and draining for a byte-wide fork with unit queues under all three policies. The TestCPU checks responses, registers and memory and has a programmable-core proof. General scheduling, capacities, shared services and TestCPU composition across all programs remain open. | Formal equivalence or a compositional proof for the generated components. |
| COMP-03 | P1 | Code | **Open.** The backend emits unsigned expressions, named pure maps, declared-capacity FIFOs around merges, variable-arity joins, held grants, route, delay, scan, bounded feedback, window, reduce and consecutive calls to one Counter. Four PDR proofs check state storage and response order under stalls. A two-slot ASIC FIFO with set/reset control passed extracted-delay backpressure simulation. The three arbiters passed 54 [post-layout contention cases](tooling/OPENROAD_EDA.md#contention-between-two-producers). General functions, service sharing beyond Counter chains, analog arbiter characterization and stateful timing closure remain open. | Every component on the main path synthesizes and runs in the emitted RTL. |
| COMP-04 | P1 | Code | **Complete for the MVP.** Seeded differential tests cover 200 arithmetic programs, 50 memory programs, 50 control programs and 50 acyclic map/buffer graphs. They detect three semantic mutations. | Detect injected faults and report coverage. |
| COMP-05 | P1 | Proof | **Complete for the current scope.** `traceability.json` links each obligation to source, node semantics, report, SVA, simulator trace and formal category. The suite requires full alignment on TestCPU. | Automated traceability check for every obligation. |

## C. Formal verification

| ID | Priority | Work | Status and evidence | Completion criterion |
| --- | --- | --- | --- | --- |
| FORM-01 | P0 | Code | **Complete.** The [EDA image](../docker/eda/Dockerfile) pins OSS CAD Suite `2026-08-30`. Local formal checks finished in this environment with zero failed assertions. | Reproducible tool versions and separate reporting for incompatible tools and failed properties. |
| FORM-02 | P0 | Proof | **Complete for the linear TestCPU.** The sequential reference matches the TNet writeback projection through the commit-order proof and inductive correspondence argument. The RTL harness relates PC, RegFile and memory in the documented architectural domain. | Independent model tied to pipeline state, RegFile and memory. |
| FORM-03 | P0 | Proof | **Complete for the programmable RTL core.** K-induction covers the packed ISA, mixed arithmetic, memory and control sequences, state equality after each step and stability after `done`. See the [proof assumptions](FORMAL_COMPLETENESS_PLAN.md#program-driven-rtl-induction). | Inductive proof for the supported ISA and final state. |
| FORM-04 | P0 | Proof | **Complete for TestCPU TNet pipeline safety.** Induction on the actual simulator rules proves in-order commit, at most one commit per ID and permanent exclusion of canceled IDs for any execution length. The RTL core proof checks PC and architectural effects. COMP-02 tracks general composition. | Reproducible cancellation and commit-order proofs in TNet and architectural state checks in RTL. |
| FORM-05 | P1 | Proof | **Complete for the unit-rate cyclic core and local arbiter.** Initial data and credit markings prove deadlock freedom and infinite firing in closed connected graphs or identify a blocking empty cycle. Local Fair merge assumes persistent contention and a ready consumer. Variable rates and open interfaces need their own contracts. | Audited assumptions and passing bounded or inductive checks. |
| FORM-06 | P1 | Proof | **Complete for the published scoped claim.** `scoped_formal_completeness.json` records seven executed RTL, protocol and progress proofs with zero `report_only` or `unsupported` entries. Excluded global obligations keep full CPU correctness open. | Formal completeness agrees with the published claim. |
| FORM-07 | P1 | Proof | **Complete for current RTL components.** Executed harnesses cover memory, next PC, branches, flush and service handshakes. The scope of the larger composition is recorded under FORM-04 and FORM-06. | Executed harnesses with published coverage. |

## D. Asynchronous backend and physical implementation

| ID | Priority | Work | Status and evidence | Completion criterion |
| --- | --- | --- | --- | --- |
| PHY-01 | P0 | Proof | **Complete at component RTL level.** The bundled-data contract assumes source stability during the transaction and proves data and control stability and order for buffer, map and fork. PHY-03 and PHY-04 address physical delays. | Component checks for delay and data-stability assumptions. |
| PHY-02 | P0 | Experiment | **Open.** The Nangate45 TestCPU passed reset and resume simulation with positive recovery and removal slack. The set/reset FIFO resumed after reset with two pending tokens in six SDF cases. The gated CPU proof requires reset to settle before issue. A formal trace reproduces the collision between reset and a write. Metastability characterization and hardware validation remain open. | Implementation-specific analysis and reset/resume cases. |
| PHY-03 | P0 | Code | **Complete for the Nangate45 scalar circuit.** Topology-specific SDC identifies the physical ports, OpenROAD implements the minimum request delay, and post-route STA measures 0.865 ns separation. | Backend-derived constraints verified by the physical tool. |
| PHY-04 | P1 | Experiment | **Complete for the Nangate45 scalar circuit.** Post-route simulation annotates cell and interconnect delays and checks all 256 inputs. TestCPU results cover STA, reset and functional equivalence in their stated scopes. | Report equivalence and violations for a named technology. |
| PHY-05 | P1 | Experiment | **Open.** The scalar circuit passed Sky130HD DRC and LVS. Six of seven isolated Nangate45 layouts passed DRC. The original two-slot FIFO has one antenna violation. The [compact FIFO](tooling/OPENROAD_EDA.md#depth-two-fifo-layout-verification) passed DRC, and its Sky130HD version also passed LVS. The original Nangate45 TestCPU had 27 antenna violations. KLayout found 24 on the programmable request-edge CPU and 31 on the synchronous CPU despite zero detailed-router violations on both. Nangate45 lacks an LVS deck. A physical prototype is still needed. | Complete DRC, LVS and timing reports. Silicon claims require hardware measurements. |
| PHY-06 | P2 | Code | **Complete for the OpenROAD flow.** The pinned image produces GDS, ODB, Verilog, SPEF and verification reports through the [documented commands](tooling/OPENROAD_EDA.md). | Reproducible automated flow with artifacts and visible failures. |

## E. Energy, performance and comparison

| ID | Priority | Work | Status and evidence | Completion criterion |
| --- | --- | --- | --- | --- |
| EVAL-01 | P0 | Code | **Complete for the programmable TestCPU.** The baseline and request-edge core have [inductive ISA proofs](FORMAL_COMPLETENESS_PLAN.md) and execute the same program with fetch, branches and memory accesses. Both [mapped ECP5 variants](tooling/DOCKER_EDA.md#matched-programmable-ecp5-cores) passed three issue profiles and met 12 MHz across five seeds each. | Match workload, width, technology, library and optimization effort. |
| EVAL-02 | P0 | Experiment | **Open.** The programmable and issue-only pairs have [power and energy estimates](tooling/OPENROAD_EDA.md#matched-programmable-asics) for three profiles using routed-netlist VCD, SPEF and Liberty. Calibration needs a reference measurement. | Publish VCD/SAIF, capacitance and library data, and the measurement method. |
| EVAL-03 | P0 | Experiment | **Open.** The [issue experiment](tooling/OPENROAD_EDA.md#matched-issue-experiment) reports area, applied throughput, energy per instruction, mean power and the highest of four equal windows per profile. The programmable pair adds routed area, power, energy per instruction, applied throughput and 17 timing samples. In the 64-iteration loop, p99 retirement intervals were 50, 400 and 650 ns for dense, sparse and burst issue respectively, including wait for issue. Physical propagation latency, instantaneous peak power, experimental maximum throughput and intervals across ASIC replicas remain open. | Tables and intervals for sparse, dense and burst workloads. |
| EVAL-04 | P1 | Experiment | **Complete for functional and abstract evaluation.** The public deterministic suite covers dense and sparse arithmetic, burst memory, adversarial control and mixed workloads. Each case compares the reference and baseline. | Representative public benchmarks with favorable and unfavorable cases. |
| EVAL-05 | P1 | Experiment | **Complete for the measured pipelines.** [Hierarchical and flat synthesis](tooling/OPENROAD_EDA.md#area-of-complete-designs) attributes the full generated pipeline to three FIFOs, the arbiter and the service. Both complete TestCPUs have per-module area, compilation time and peak memory results in the same library. The isolated sweep covers four capacities and two policies. | Breakdown explaining implementation costs and trade-offs. |
| EVAL-06 | P1 | Experiment | **Complete within the sampled ranges.** FIFO area covers capacities 1, 2, 4 and 8. The two-slot FIFO SDF test uses three stalls and two delay selections. The [arbiter sweep](tooling/OPENROAD_EDA.md#contention-between-two-producers) uses nine arrival skews under all three policies. Only the synchronous [programmable core](tooling/OPENROAD_EDA.md#matched-programmable-asics) meets 8.55 ns. Estimated request-edge energy savings exceed 10% in sparse and burst profiles and reach 6.2% under dense issue. | Identify where the compared implementations gain, tie or lose. |
| EVAL-07 | P1 | Documentation | **Complete.** The [evaluation protocol](EVALUATION_PROTOCOL.md) fixed the baseline, environment, metrics, guardrails and 10% threshold before physical measurement. | Record hypotheses, metrics and thresholds before measurement. |

## F. Reproducibility and publication

| ID | Priority | Work | Status and evidence | Completion criterion |
| --- | --- | --- | --- | --- |
| REPRO-01 | P0 | Code | **Complete.** The full reproduction runs locally and in the pinned EDA environment. | Record tool versions across tests, simulation, HDL, synthesis and formal verification. |
| REPRO-02 | P1 | Code | **Complete.** Tests distinguish missing tools, incompatibility, failed checks, incomplete results and passes. An incomplete proof retains that status. | Tested classification with no false pass. |
| REPRO-03 | P1 | Documentation | **Complete for the artifact.** Published Docker commands and `reproduction_manifest.json` record commit, working-tree state, hashes, tools and seed. | An independent reader can reproduce the results. |
| REPRO-04 | P1 | Documentation | **Complete.** The [claims matrix](CLAIMS_MATRIX.md) defines the evidence boundary for the specification, paper, README and evaluation. | A single matrix links claims, evidence and limitations. |

## Execution order

1. Establish reproducible verification with FORM-01 and REPRO-01.
2. Fix the comparison baseline and criteria with EVAL-01 and EVAL-07.
3. Establish the core theorems with SEM-01, SEM-02, COMP-01 and COMP-02.
4. Connect the TestCPU proof end to end through FORM-02 to FORM-04.
5. Validate the physical backend through PHY-01 to PHY-04.
6. Measure advantages, limits and regressions through EVAL-02 to EVAL-06.
7. Expand the language, PHY-06 and remaining P2 work as the results justify.
