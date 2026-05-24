# TRAMA v1.6 Token Accounting

TRAMA treats streams and effect results as linear resources. Token accounting is
the static, structural analysis that summarizes how each primitive consumes and
produces tokens.

The compiler emits `token_accounting.json` for every design.

## Instance Fields

Each instance records:

- node ID
- node kind
- primitive
- classification
- consumed token counts per input
- produced token counts per output
- token ratio
- static conservation category
- notes such as buffer depth or merge policy

Example classifications:

- `conservative`: one input token produces one output token
- `duplicating`: explicit `fork2`
- `filtering`: `filter`, which emits zero or one output
- `joining`: `join2` or `join3`
- `merging`: explicit `merge2`
- `discarding`: explicit `drop`
- `source`: declared graph input
- `sink`: declared graph output

## Why It Matters

Token accounting helps detect the mistakes TRAMA is designed to prevent:

- implicit fanout
- implicit discard
- implicit many-to-one merge
- hidden backend duplication
- untracked source or sink boundaries

It also gives activity and energy estimation a structural baseline. A fork has
a different token ratio from a map; a join has different activity implications
from a buffer; a filter intentionally removes tokens.

## Limitations

v1.6 token accounting is static and structural. It does not fully prove dynamic
behavior caused by predicates, arbitration schedules, environment timing, or
service implementations. Runtime traces, generated properties, HDL simulation,
and formal tools provide additional evidence, but token accounting remains a
separate design sanity check.
