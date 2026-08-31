# TRAMA evaluation protocol

This protocol fixes the comparison rules before any claim that TRAMA is better
than a synchronous implementation. A result that does not satisfy every
required comparability check is reported as inconclusive, not as a win or loss.

## Implementations and workloads

- Compare functionally equivalent RTL with identical architectural state,
  operand width, program, initial memory, and termination rule.
- Use the generated single-issue TestCPU as the primary synchronous baseline.
- Report arithmetic, memory, branch/flush, sparse, dense, and burst workloads
  separately; do not average away an unfavorable workload.
- Compile both designs with the same tool version, standard-cell library,
  process corner, voltage, temperature, constraints, and optimization effort.

## Required metrics

Report area, maximum sustainable throughput, end-to-end latency, average and
peak power, energy per committed instruction/event, and implementation
overheads for buffers, arbitration, control, and services. Report repetitions,
seeds, confidence intervals, and every failed or timed-out run.

Abstract TNet events and weighted energy units are diagnostic metrics only.
They must never be numerically compared with VCD toggles, watts, joules, cell
area, or clock cycles.

## Decision thresholds

A “better” claim requires all correctness checks to pass and a statistically
supported improvement of at least 10% in the claimed primary metric without a
regression greater than 10% in any declared guardrail metric. The primary
metric and guardrails must be named before running a benchmark. Results within
those bands are ties. Any missing common-library timing or power report makes
physical superiority inconclusive.

Current primary metric: energy per committed instruction. Guardrails: area,
throughput, p99 latency, and peak power. This choice may only be changed in a
new version of this protocol recorded before collecting replacement results.
