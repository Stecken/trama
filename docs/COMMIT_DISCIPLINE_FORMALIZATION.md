# Commit Discipline Formalization

TRAMA v2.7 adds a bounded formal harness for the local commit/writeback
discipline. The goal is to check the safety of the explicit
`Speculative<T> -> Committed<T>` boundary without claiming full pipeline or CPU
correctness.

## Checked Commit Properties

The generated `formal/commit_discipline_safety.sv` harness checks:

- `COMMIT_CONSUMES_SPECULATIVE`
- `COMMIT_PRODUCES_COMMITTED`
- `COMMIT_PRESERVES_ORDER`
- `PIPELINE_WRITEBACK_REQUIRES_COMMITTED`
- `TESTCPU_WRITEBACK_REQUIRES_COMMITTED`
- `STORE_REQUIRES_COMMITTED_VALUE`
- `ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT`

The model uses a small symbolic stream with two-bit sequence IDs. Inputs are
assumed to arrive in stream order, and the harness asserts that fired commit
outputs are committed, non-canceled, and preserve the expected bounded order.
Writeback requests are assumed to represent the generated writeback boundary,
and the harness asserts that architectural writes require both a committed value
and an explicit prior commit boundary.

## What Is Not Proved

The v2.7 harness is not a full proof of TestCPU or any generated HDL pipeline.
It does not prove:

- decode/operand/execute functional correctness
- branch target correctness
- flush reachability across a real hardware network
- final architectural state equality with the reference interpreter
- unbounded commit order
- unbounded progress, fairness, or liveness
- post-layout bundled-data timing

Those obligations remain simulation/reference-level, report-only, placeholder,
or deferred unless a later version adds a stronger pipeline or graph-level
proof.

## Failure Triage

If `commit_discipline_safety.sby` fails, TRAMA reports the failure as a real
`commit_discipline_harness` failure. Do not classify it as skipped or
incomplete. The next step is to inspect the generated logs and decide whether
the problem is:

- RTL/model behavior that violates the commit/writeback boundary
- missing or too-weak harness assumptions
- an over-strong property definition
- an unsupported formal-tool behavior

## Reporting

`formal.json` and `report.txt` include:

- `commit_harnesses_total`
- `commit_harnesses_checked`
- `commit_harnesses_passed`
- `commit_harnesses_failed`
- `commit_harnesses_skipped`
- `commit_checked_ratio`

The overall formal status can still be `incomplete` when unrelated required
obligations remain placeholder/report-only/unsupported. A passing commit harness
only justifies the local bounded commit/writeback safety claim.
