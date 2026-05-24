# State Service Formalization

TRAMA v2.6 adds bounded formal harnesses for architectural state services. The
goal is narrower than full pipeline or CPU correctness: check small local
RegFile and MemoryService safety rules while keeping global reference matching
and unbounded progress obligations honest.

## Service-Level Formalization

A service-level harness models one ordered service instance with symbolic
requests over a small state space. It checks the safety contract of the service
interface independent from a complete generated TestCPU pipeline.

The v2.6 harnesses are generated under `formal/` when the lowered graph uses the
corresponding service type:

- `regfile_service_safety.sv` / `.sby`
- `memory_service_safety.sv` / `.sby`

These files are runnable with SymbiYosys when the formal toolchain is available.
If the toolchain is unavailable, TRAMA reports the harnesses as skipped with an
explicit reason.

## Bounded RegFile Model

The RegFile harness uses a four-register, 32-bit abstract model. It checks:

- `REGFILE_WRITE_REQUIRES_COMMITTED_VALUE`
- `REGFILE_WRITE_UPDATES_ARCH_STATE_IN_ORDER`
- `REGFILE_READ_RETURNS_CURRENT_COMMITTED_STATE`
- `REGFILE_SERVICE_CALLS_ARE_ORDERED`

The harness assumes service requests obey the committed-write interface. Under
that constrained environment, it asserts that fired writes are committed, writes
update the modeled state in order, and reads observe the current modeled state.

## Bounded Memory Model

The MemoryService harness uses four aligned 32-bit words. It checks:

- `MEMORY_WRITE_REQUIRES_COMMITTED`
- `MEMORY_WRITE_UPDATES_STATE_IN_ORDER`
- `MEMORY_READ_RETURNS_CURRENT_STATE`
- `MEMORY_SERVICE_CALLS_ARE_ORDERED`
- `MEMORY_ADDRESS_ALIGNED`

The harness assumes read/write requests use aligned addresses and that write
requests carry committed values. It asserts those assumptions at the service
boundary and checks ordered updates/read visibility in the bounded memory model.

## Coverage Metrics

`formal.json` and `report.txt` include state-service metrics:

- `service_harnesses_total`
- `service_harnesses_checked`
- `service_harnesses_passed`
- `service_harnesses_failed`
- `service_harnesses_skipped`
- `service_checked_ratio`
- `architectural_state_checked_ratio`

The ratios measure whether generated service harnesses were actually checked by
the formal tool. A failed service harness remains a real failure. A missing tool
keeps the service checked ratio below 1.0 and records a skipped reason.

## What Remains Report-Only

v2.6 does not prove complete TestCPU architectural correctness. The following
remain simulation/reference-level or report-only unless a later version adds a
pipeline or graph-level proof:

- final RegFile state matches the reference interpreter
- final MemoryService state matches the reference interpreter
- TestCPU writeback reaches RegFile only after the whole commit path
- Store reaches MemoryService only after the whole commit path
- branch/flush global control-flow behavior
- unbounded liveness, fairness, and progress

## Limitations

The v2.6 harnesses are intentionally small bounded models. They do not prove an
unbounded register file, unbounded memory, timing closure, metastability
freedom, post-layout delay matching, or full CPU correctness. They make local
state-service assumptions explicit and executable so failures can be triaged as
RTL/model bugs, harness assumption gaps, or property-definition mistakes.
