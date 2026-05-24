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

v2.9.0 adds a TRAMA-native graph invariant checker:

- producer/consumer channel endpoints are checked against declared ports
- implicit fanout, implicit merge, and implicit discard are rejected
- feedback cycles without explicit buffering are reported
- arbitration points must be explicit and policy-bearing
- effectful services must carry ordering-domain metadata
- architectural state services keep a visible single-writer structure
- speculative values must cross a committed boundary before state writes

The checker is static and independent of HDL formal tools. It does not claim
full TestCPU CPU correctness, unbounded liveness, timing closure, or
post-layout correctness.

## Path A: Architecture Expansion

- v2.1.0: MemoryService. Status: implemented.
- v2.2.0: TestCPU Load/Store instructions using MemoryService. Status: implemented.
- v2.3.0: minimal Branch/Jump with an honest PC/reference model. Status: implemented.
- v2.4.0: explicit Flush/Rollback traces for canceled speculative tokens. Status: implemented.
- v2.5.0: optional tiny RISC-V-like structured-token subset. Status: implemented.

## Path B: Verification Expansion

- v2.6.0: bounded RegFile and MemoryService formal harnesses. Status: implemented.
- v2.7.0: selected commit-discipline formalization. Status: implemented.
- v2.8.0: bounded pipeline-level invariant checks. Status: implemented.
- v2.9.0: TRAMA-native graph invariant checker. Status: implemented.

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
