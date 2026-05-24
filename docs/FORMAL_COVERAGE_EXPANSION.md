# TRAMA v1.8 Formal Coverage Expansion

TRAMA v1.8 expands bounded formal coverage for local safety obligations while
keeping the reporting model honest. A formal run may execute cleanly and still
be `incomplete` when required obligations remain placeholder, unsupported, or
only documented for later work.

## Formal Coverage

Formal coverage is the fraction of semantic obligations that are represented by
real generated checks in the formal harness.

`formal.json` records:

- `total_obligations`: checked plus report-only plus placeholder plus unsupported
  obligations.
- `checked_obligations`: obligations with an implemented bounded formal check.
- `report_only_obligations`: obligations recorded for traceability but not
  asserted.
- `placeholder_obligations`: required obligations whose harness is not strong
  enough yet.
- `unsupported_obligations`: required obligations outside the current bounded
  formal model.
- `failed_obligations`: checked obligations whose formal run produced a failure.
- `checked_ratio`: checked obligations divided by total obligations.
- `required_checked_ratio`: checked obligations divided by required obligations.
- `incomplete_reason_summary`: short reasons explaining why the result is not a
  full pass.

Required obligations are safety or boundedness obligations unless explicitly
classified as `report_only`. Optional obligations are currently limited to
report-only assumptions, covers, deferred reference checks, and documented
liveness/fairness work.

## Required Versus Optional

A required checked obligation contributes to pass/fail. If it fails, the formal
status is `failed`.

A required placeholder obligation contributes to `incomplete`. It must not be
reported as checked and must not be hidden as skipped.

An unsupported obligation also contributes to `incomplete` because it is not
proved by the current bounded harness.

A report-only obligation is listed in reports but is not emitted as a hard
assertion. TRAMA may keep the overall status `incomplete` while report-only
obligations remain, because they still represent known verification debt.

## Safety-First Strategy

v1.8 prioritizes local safety checks:

- buffer occupancy remains bounded
- buffer output is not requested while empty
- buffer input is backpressured while full
- fork outputs complete together for one accepted input
- fork input acknowledgement waits for all outputs
- join output occurs only when all inputs are present
- drop produces no output
- drop acknowledgement is tied to valid input
- priority merge output comes from a valid selected input
- priority merge does not take two inputs for one output

These checks are bounded model checks. They do not prove physical timing,
metastability behavior, delay matching, or unbounded progress.

## Deferred Obligations

The following remain intentionally deferred unless a stronger harness is added:

- unbounded liveness and eventual progress
- fairness of arbiters and fair merges
- FIFO payload ordering beyond simple occupancy safety
- graph-wide pipeline reference equivalence
- service ordering and architectural state proofs beyond simulation/reference
  checks
- post-synthesis or post-layout power/timing behavior

Deferred obligations must be classified as `report_only`, `placeholder`, or
`unsupported` with a reason.

## Incomplete Status

TRAMA computes `incomplete` when the formal tool did not report a hard failure
but one or more obligations still cannot support a full pass:

- placeholder obligations remain
- unsupported obligations remain
- report-only obligations remain
- the tool run is inconclusive

TRAMA computes `passed` only when the selected formal checks pass and no
placeholder, unsupported, or report-only obligations remain in the result.

TRAMA computes `failed` when a checked assertion fails. A real BMC failure must
stay visible as `failed`; it must not be reclassified as skipped.

## Target Coverage For v1.8

The v1.8 target is measurable progress, not complete proof coverage:

- buffer, fork, join, drop, and priority merge have runnable local safety
  harnesses
- checked coverage increases for component-local obligations
- `failed_obligations` remains zero for the hardened local checks
- incomplete obligations remain explicitly listed

Example commands:

```sh
python3 -m trama examples/fork.trama --formal --formal-depth 10 -o build/fork_formal
python3 -m trama examples/merge.trama --formal --formal-depth 10 -o build/merge_formal
python3 -m trama examples/minipipe.trama --formal --formal-depth 10 -o build/minipipe_formal
```
