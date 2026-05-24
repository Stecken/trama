# MemoryService

TRAMA v2.1 adds `MemoryService` as an explicit ordered architectural state
service. This version does not add Load/Store instructions to TestCPU. The goal
is to make memory effects visible in the graph before integrating them into an
ISA pipeline.

## Purpose

`MemoryService` models word-addressed state behind explicit service calls:

```trama
mem0.read(addr: UInt<32>) -> Effect<UInt<32>>
mem0.write(addr: UInt<32>, value: Committed<UInt<32>>) -> Effect<Ack>
```

The built-in default instance is `mem0: MemoryService` when `mem0` appears in an
entry body, matching the MVP style used for `regs0`.

## Address Model

Addresses are `UInt<32>` byte addresses. v2.1 accepts aligned word addresses
only. An address is valid when:

- `0 <= addr <= 2^32 - 1`
- `addr % 4 == 0`

The simulator stores memory words in JSON using decimal string address keys.
Missing words read as zero.

## Word Width

Memory words are `UInt<32>`. Simulator writes are masked to 32 bits. This is an
abstract architectural model, not a physical SRAM macro model.

## Read And Write Methods

`mem0.read(addr)` consumes one request token and produces the current ordered
word value at `addr`.

`mem0.write(addr, value)` consumes one committed value and produces `Ack`.
Writes require `Committed<UInt<32>>`; speculative and plain values are rejected.
In v2.1, write addresses are constant aligned addresses in the lowered MVP.
Dynamic write addresses are deferred until Load/Store integration.

## Ordering Domain

All calls to one memory service instance use `ordering_domain=service:<id>`.
The simulator executes calls in graph/token order. TRAMA reports this ordering
domain in `report.txt`, `tnet.json`, `properties.sv`, and `simulation.json`.

## Fixture Format

Initial memory is optional and lives under `services.<service_id>.memory`:

```json
{
  "addrs": [0, 4],
  "services": {
    "mem0": {
      "memory": {
        "0": 42,
        "4": 7,
        "8": 0
      }
    }
  }
}
```

The simulator emits:

- `memory_call_trace`
- `memory_read_trace`
- `memory_write_trace`
- `final_memory_state`

## Obligations

MemoryService introduces these semantic obligations:

- `MEMORY_READ_RETURNS_CURRENT_STATE`
- `MEMORY_WRITE_REQUIRES_COMMITTED`
- `MEMORY_WRITE_UPDATES_STATE_IN_ORDER`
- `MEMORY_SERVICE_CALLS_ARE_ORDERED`
- `MEMORY_ADDRESS_ALIGNED`

In v2.1 these obligations are enforced or observed by static checks and the
abstract simulator, and are report-only for HDL formal harnesses. They must not
be counted as full formal memory correctness.

## Limitations

- No TestCPU Load/Store instructions in v2.1.
- No byte lanes, masks, atomics, cache, MMIO, exceptions, or memory hierarchy.
- Dynamic write addresses are deferred.
- Formal memory service harnesses are deferred.
- Energy remains an abstract weighted activity estimate, not joule-level power.

## Future Work

Future versions may add TestCPU Load/Store instructions, dynamic effective
addresses, bounded service-level formal harnesses, VCD/SAIF activity from memory
interfaces, and physical memory assumptions for ASIC-oriented flows.
