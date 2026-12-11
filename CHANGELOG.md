# Changelog

## [Unreleased]

- The compiler diagnoses join rate obligations, protects commit and service
  capabilities, and reports the scope of generated assertions and executed proofs.
- Linear unsigned map/filter/buffer/scan pipelines have clocked RTL and ACT
  CHP targets. The ACT test also synthesizes bundled-data production rules and
  reports their observed outputs and interference warnings. Async RTL can lower pure unary forwarding calls. Independent
  merge trees can replay ambiguous equal-valued inputs with a prefix search.
- Less-than comparisons in filters now preserve the following pipeline stages.
- A SAT checker compares every input and control combination of a supported
  stateless UInt pipeline with the TNet semantics before and after synthesis.
- Post-route checks reproduce and repair a fast-corner Sky130HD request-delay
  violation. Extracted timing reports cover PC output visibility on both
  programmable Nangate45 cores.
- Repository scripts are grouped by [workflow](scripts/README.md). The
  top-level TestCPU reproduction command still runs the complete suite.
- The README and technical guides include diagrams for the compiler, TNet,
  asynchronous hardware and release process. The work catalog and
  [resource-language paper](docs/RESOURCE_LANGUAGE_PAPER.md) are available in English.

- Generated merge channels now use their declared FIFO capacities, fixing a
  handshake deadlock when a fork drives both inputs. RTL and synthesized
  trace comparisons can report a replayable TNet merge schedule.
- The compiler supports named pure scalar maps. The generated direct
  fork/merge has an exhaustive digital order and drain check for every policy.
- The 32-bit two-slot FIFO passed layout DRC on compact Nangate45 and
  Sky130HD floorplans and LVS on Sky130HD.
- An ASIC set/reset option fixes premature FIFO acknowledgment in the tested
  Nangate45 layout. Routed delay simulations cover backpressure and reset.
- The synchronous baseline now reaches the end of a full 256-instruction
  image and initializes fixture memory for reference comparisons.
- Adjacent calls can share a 32-bit counter. The RTL comparison checks the
  responses and the final counter value against a single TNet firing schedule.
- The complete programmable request-edge CPU and a synchronous baseline run
  the same loaded program on ECP5 cell models, with five placement seeds.
- The synchronous program core has an ISA induction proof with arbitrary
  issue stalls. Named and inline predicates can compare modular unsigned
  expressions in maps, filters and routes.
- A Nangate45 request-delay option fixes early offers in the tested merge
  layouts. All three policies pass the extracted contention sweep and DRC.
- The physical evaluation reports hierarchical and flat area for both
  programmable CPUs and for a complete generated merge/counter pipeline.
  The two routed CPUs have energy estimates across three issue profiles,
  independent antenna checks and retirement latency distributions.
- The asynchronous backend synthesizes compound fixed-width unsigned updates
  for maps, scans, bounded feedback and grouped reductions. Four PDR proofs
  verify the accumulator and output storage under backpressure.
- Independent merge trees can replay a TNet schedule for the observed output
  without enumerating channel states when source heads identify the words.
- A version preparation command updates the changelog and release notes, and
  the release workflow can create the matching tag and GitHub draft.

## [2.12.0] — 2026-12-10

### Added

- Clockless elastic FIFOs, transactional fork and join, a held-grant merge,
  scalar routing and arithmetic, stateful grouping, and a single-client Counter
  for the [documented RTL fragment](docs/ASYNC_BACKEND_REFINEMENT.md).
- Comparison of observed transactions at generated RTL ports and in synthesized
  Yosys netlists, with 23 reproducible graph fixtures.
- An inductive TestCPU commit-order and cancellation proof, an elastic-stage
  event-safety proof, and a closed unit-rate graph progress theorem.
- FPGA validation on iCE40 and ECP5, plus OpenROAD layouts, timing checks,
  power estimates, and a [physical validation workflow](docs/tooling/OPENROAD_EDA.md).
- Installable release packages, GitHub checks, and contributor documentation.
- [Apache License 2.0](LICENSE) for TRAMA and its release packages.

### Fixed

- TestCPU reaches PC 256 when it falls through the last slot of a full
  instruction store. A branch from address 255 to address 0 still redirects.
- HDL comparison derives its results from observed DUT signals. Required
  comparisons now fail on mismatches or unsupported fixtures.
- The source and RTL agree on fixed-width scalar arithmetic, Boolean map
  results, and singleton windows in the supported cases.

See [2.12.0 release notes](docs/releases/v2.12.0.md) for verification scope.

## Earlier development milestones

| Version | Milestone |
| --- | --- |
| 2.11 | Formal coverage for effect and service discipline |
| 2.10 | Reusable coverage metrics and formal claim bookkeeping |
| 2.9 | Graph invariant checker and traceable diagnostics |
| 2.6–2.8 | Bounded state, commit, and pipeline checks |
| 2.1–2.5 | MemoryService, loads and stores, redirects, rollback, and structured RISC-V-like tokens |
| 1.9–2.0 | TestCPU demonstrator and its first paper artifact |
| 1.6–1.8 | Source front end, formal contracts, and coverage reporting |
| 1.0–1.5 | HDL components, EDA toolchain, synthesis, and activity reporting |
| 0.1–0.9 | TNet lowering, linear resources, token simulation, services, and initial HDL tooling |

[Unreleased]: https://github.com/Stecken/trama/commits/main/
[2.12.0]: docs/releases/v2.12.0.md
