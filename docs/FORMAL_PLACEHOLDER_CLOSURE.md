# Formal Placeholder Closure

TRAMA v2.11 closes the local formal placeholders that can be checked without a
full TestCPU reference-equivalence proof.

The goal is narrower than complete formal CPU correctness. v2.11 adds one
bounded harness for effect and service discipline and promotes only obligations
that the harness can honestly cover.

## Newly Checked Obligations

The v2.11 bounded `effect_service_discipline_safety` harness covers:

- `READ_OPERANDS_RETURNS_CURRENT_COMMITTED_REGS`
- `SPECULATIVE_VALUE_CANNOT_WRITE_ARCH_STATE`
- `EFFECT_NOT_ALLOWED_IN_PURE_MAP`
- `SERVICE_CALL_CONSUMES_ONE`
- `SERVICE_CALL_PRODUCES_ONE_RESPONSE`
- `SERVICE_CALLS_TO_SAME_INSTANCE_ARE_ORDERED`

These were previously placeholder obligations in the TestCPU artifact.

## Harness Model

The harness is a small symbolic model for:

- one bounded service request outstanding
- one response per accepted service request
- same-instance calls sharing an ordering domain
- architectural writes requiring committed values
- speculative values being blocked from architectural state
- operand reads observing committed RegFile state in the local abstraction
- effectful work appearing only in explicit effect contexts

The harness uses assumptions for environment obligations such as well-formed
service metadata and bounded request sequencing. Those assumptions are also
checked statically by graph invariants and effects/service analysis.

## What Remains Incomplete

The following are still not complete formal CPU correctness:

- final RegFile and MemoryService state equivalence to a formal reference model
- branch PC equivalence to a formal reference model
- flush broadcast reachability as hardware
- unbounded liveness and fairness
- post-synthesis or post-layout correctness

`formal.json` must therefore continue to report `formal_completeness.status` as
`not_complete` unless those remaining proof obligations are actually checked.

## Expected v2.11 Outcome

For the TestCPU artifact under OSS CAD Suite:

- the new effect/service harness should run and pass
- `placeholder_obligations` should drop to zero for the base TestCPU fixture
- `required_checked_ratio` should reach `1.0`
- overall formal status may remain `incomplete` because report-only obligations
  remain
- the proof claim remains `bounded_local_formal_only`
