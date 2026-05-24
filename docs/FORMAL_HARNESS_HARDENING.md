# Formal Harness Hardening

TRAMA v1.4.1 makes formal output explicit about what was checked, what was
only recorded, and what remains incomplete. A passing formal run must not hide
placeholder harnesses or unchecked obligations.

## Terms

- Checked property: a bounded formal assertion backed by a concrete harness and
  executed by the selected formal tool.
- Unchecked obligation: a semantic obligation recorded in TRAMA metadata but
  not asserted by the current formal harness.
- Placeholder harness: generated scaffolding that preserves traceability but is
  not strong enough to prove the obligation it names.
- Report-only obligation: an obligation intentionally emitted for traceability,
  simulation comparison, documentation, or future proof work; it is not a hard
  formal assertion.
- Assume: an environment constraint used by a harness. It is not proof of the
  assumed behavior.
- Assert: a safety property the harness attempts to prove.
- Cover: a reachability target showing that a basic transaction or state can be
  reached; it is not a safety proof.

## Status Rules

- `passed`: every runnable checked assertion passed and no placeholder or
  unsupported obligations remain in the compiled graph.
- `failed`: at least one runnable checked assertion failed, timed-in BMC found a
  counterexample, or the formal command failed. Real BMC failures are never
  converted to skipped.
- `skipped_tool_missing`: formal artifacts were generated, but no supported
  formal tool was available.
- `incomplete`: runnable checks did not fail, but some obligations are
  placeholder, report-only, unsupported, or otherwise not fully checked.
- `timeout`: a formal command timed out.

## Obligation Classification

Each obligation carries:

- `formal_status`: `checked`, `report_only`, `placeholder`, or `unsupported`.
- `expected_harness`: `component`, `node`, `graph`, or `none`.
- `reason`: present when the obligation is not checked.

`formal.json` separates `checked_assertions`, `report_only_obligations`,
`placeholder_obligations`, `unsupported_obligations`, `failed_assertions`, and a
`formal_summary`.

## Hardened Primitive Harnesses

v1.4.1 prioritizes local safety checks for:

- `async_buffer`
- `async_fork2`
- `async_join2`
- `async_drop`
- `async_merge2_priority`

These harnesses use minimal request/acknowledge assumptions, assert only local
safety properties, and include cover statements for basic transactions.

Current safety focus:

- no output without valid input
- no duplicate selected output in a single transaction
- no buffer overflow or underflow
- no acknowledgement without a valid request where applicable
- merge output comes from one selected valid input

Liveness and fairness requirements remain assumptions, covers, report-only
items, or unsupported entries until a fair environment model exists.

## Triage

When a BMC failure appears:

1. Inspect `failed_assertions` in `formal.json`.
2. Open the listed `sby_file` and any `failing_trace_log_paths`.
3. Classify the issue as one of:
   - property is too strong or wrong
   - harness assumptions are insufficient
   - component RTL or abstract component model is wrong
   - toolchain incompatibility
4. Keep the run status `failed` until the property, harness, or RTL is fixed.

## Limitations

Current primitive harnesses are bounded and local. They do not prove full graph
correctness, end-to-end data equivalence, unbounded liveness, physical timing,
metastability behavior, or post-layout asynchronous delay matching.
