# Pipeline Invariants

TRAMA v2.8 adds a bounded formal harness for local pipeline-level invariants.
This is a step above primitive, service, and commit harnesses, but it is still
not a full CPU proof.

## Checked Invariants

The generated `formal/pipeline_invariants_safety.sv` harness checks a small
symbolic TestCPU-like pipeline with one-instruction, two-instruction, and
dependency-pair traces.

The checked obligations include:

- `DECODE_PRODUCES_ONE_DECODED_INSTR`
- `READ_OPERANDS_CONSUMES_DECODED_INSTR`
- `EXECUTE_ALU_PRODUCES_ONE_EXEC_RESULT`
- `EXEC_RESULT_IS_SPECULATIVE_BEFORE_COMMIT`
- `PIPELINE_PRESERVES_INSTRUCTION_ORDER`
- `TESTCPU_DECODE_ONE`
- `TESTCPU_EXECUTE_ALU_MATCHES_ISA`
- `TESTCPU_RESULT_SPECULATIVE_BEFORE_COMMIT`

The harness tracks a small sequence ID through decode, operand read, execute,
commit, and writeback. It checks that stage identity and order are preserved
and that writeback destination/value metadata matches the committed execution
result in the bounded model.

## Bounded ALU Model

The v2.8 ALU model covers the local arithmetic/logic cases:

- `MovImm`
- `Add`
- `AddImm`
- `Sub`
- `And`
- `Or`
- `Xor`

Load/Store memory behavior, branch/jump PC behavior, flush reachability, final
state reference equality, and tiny RISC-V mapping remain simulation/reference
level obligations unless a later version adds stronger pipeline or graph-level
proofs.

## Coverage Metric

`formal.json` and `report.txt` include:

- `pipeline_harnesses_total`
- `pipeline_harnesses_checked`
- `pipeline_harnesses_passed`
- `pipeline_harnesses_failed`
- `pipeline_harnesses_skipped`
- `pipeline_checked_ratio`

The metric reports whether generated pipeline invariant harnesses were actually
run by the formal tool. A failed pipeline invariant remains a real failure and
is classified as `pipeline_invariant_harness`.

## Limitations

The harness is bounded and symbolic. It does not prove unbounded pipeline
correctness, complete TestCPU ISA correctness, final architectural state
matching, branch speculation, memory ordering beyond the existing service
harness, post-synthesis behavior, or physical timing assumptions.

An overall formal status of `incomplete` remains expected while other required
obligations are placeholder, report-only, or unsupported.
