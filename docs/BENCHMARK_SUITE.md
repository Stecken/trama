# Benchmark, breakdown, and sensitivity suite

`python3 scripts/evaluation/run_benchmark_suite.py` writes
`build/benchmark_suite.json`. The suite deterministically generates five public
TestCPU workloads: dense arithmetic, sparse arithmetic, burst memory,
branch/flush-heavy control, and a mixed burst. Every case is checked against
the architectural reference and the synchronous single-issue functional
baseline.

The report separates four diagnostic sensitivity axes:

- buffer capacity 1/2/4/8 under an eager consumer;
- Fair-merge contention from zero to 64 competing right-side tokens;
- linear abstract delay scales 0.5/1/2/4;
- dense, sparse, and burst event schedules.

It also publishes per-operator weighted-energy breakdowns. In the current
default abstract model, service calls account for 30%, operand reads for 25%,
and each of decode/execute/speculative-tag for 11% of operator energy across
the suite. Buffer depth does not change step count under the eager untimed
scheduler; this negative result is retained rather than interpreted as a
physical capacity-independent result.

The suite is diagnostic. Event schedules add explicit idle slots outside the
untimed TNet semantics, delay scales are projections, and energy remains in
uncalibrated abstract units. Therefore the report deliberately sets
`physical_superiority_supported=false`; common-library post-layout power and
timing are still required to locate a physical win/tie/loss boundary.
