# TRAMA Roadmap

This roadmap extends the v2.0 paper artifact while preserving reproducibility.
Each version must add normative documentation, tests, examples or fixtures when
relevant, and must keep the TestCPU artifact reproduction script working.

Status words remain meaningful:

- `passed`: the requested check ran and passed.
- `failed`: the requested check ran and exposed a real failure.
- `skipped`: the required external tool or input was unavailable, with a reason.
- `incomplete`: tools ran, but required obligations remain report-only,
  placeholder, or unsupported.
- `report_only`: obligation is documented and reported but not asserted.
- `placeholder`: a harness/artifact exists but does not yet prove the
  obligation.
- `unsupported`: the current version intentionally lacks support.

TRAMA must not claim silicon-proven ASIC status, joule-level power, or full CPU
formal correctness unless those claims are backed by generated evidence.

## Current Version

v2.2.0 adds TestCPU `Load` and `Store` instructions using the explicit
`MemoryService` introduced in v2.1:

- `mem0.read(addr: UInt<32>) -> Effect<UInt<32>>`
- `mem0.write(addr: UInt<32>, value: Committed<UInt<32>>) -> Effect<Ack>`

It adds sequential reference memory comparison, Load/Store simulation traces,
effective-address validation, memory activity/energy contributions, examples,
and report/properties obligations. Branch/Jump are not part of v2.2.

## Path A: Architecture Expansion

- v2.1.0: MemoryService. Status: implemented.
- v2.2.0: TestCPU Load/Store instructions using MemoryService. Status: implemented.
- v2.3.0: minimal Branch/Jump with an honest PC/reference model.
- v2.4.0: explicit Flush/Rollback for canceled speculative tokens.
- v2.5.0: optional tiny RISC-V-like subset after v2.1-v2.4 are stable.

## Path B: Verification Expansion

- v2.6.0: bounded RegFile and MemoryService formal harnesses.
- v2.7.0: selected commit-discipline formalization.
- v2.8.0: bounded pipeline-level invariant checks.
- v2.9.0: TRAMA-native graph invariant checker.

## Path C: Energy And ASIC Evaluation Expansion

- v3.0.0: VCD/SAIF activity pipeline.
- v3.1.0: post-synthesis area/activity correlation.
- v3.2.0: optional OpenLane/OpenROAD integration.
- v3.3.0: physical assumptions validation report.
- v3.4.0: comparative synchronous baseline.

## Reproducibility Gate

Before closing a version, run:

```sh
python3 -m unittest discover -s tests
python3 -m compileall -q trama
bash scripts/reproduce_testcpu.sh
python3 scripts/collect_artifact_summary.py
```

If `/tmp/oss-cad-suite/bin` exists, TRAMA should prefer it for Yosys, HDL
simulation, and formal checks. External tool failures must remain visible in
the generated reports.
