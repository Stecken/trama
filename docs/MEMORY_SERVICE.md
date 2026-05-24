# MemoryService

TRAMA v2.1 adds `MemoryService` as an explicit ordered architectural state
service. TRAMA v2.2 integrates that service with TestCPU `Load` and `Store`
instructions while keeping the model small and simulator/reference oriented.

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
In standalone v2.1 memory-service pipelines, write addresses are constant
aligned addresses in the lowered MVP. In TestCPU v2.2 Load/Store programs,
effective addresses are computed by the TestCPU simulator/reference path from
`regs[base] + offset`.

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

In v2.1/v2.2 these obligations are enforced or observed by static checks and
the abstract simulator, and are report-only for HDL formal harnesses. They must
not be counted as full formal memory correctness.

TestCPU v2.2 adds:

- `LOAD_READS_MEMORY_BEFORE_WRITEBACK`
- `STORE_REQUIRES_COMMITTED_VALUE`
- `EFFECTIVE_ADDRESS_IS_ALIGNED`
- `LOAD_STORE_REFERENCE_MATCH`
- `MEMORY_STATE_MATCHES_REFERENCE`

## Limitations

- No byte lanes, masks, atomics, cache, MMIO, exceptions, or memory hierarchy.
- Standalone dynamic write addresses outside TestCPU Load/Store are deferred.
- Formal memory service harnesses are deferred.
- Energy remains an abstract weighted activity estimate, not joule-level power.

## Future Work

Future versions may add general dynamic memory-service calls outside TestCPU,
bounded service-level formal harnesses, VCD/SAIF activity from memory
interfaces, and physical memory assumptions for ASIC-oriented flows.
