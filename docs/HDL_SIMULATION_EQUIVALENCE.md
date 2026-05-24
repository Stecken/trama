# TRAMA v0.9 HDL Simulation Equivalence

TRAMA v0.9 connects the abstract TNet simulator to the generated HDL backend through observable simulation equivalence.

## TNet Simulation vs HDL Simulation

The TNet simulator executes the graph-level token-flow semantics directly. It models channels, bounded queues, services, RegFile state, commit traces, and supported operators without requiring generated RTL to be complete.

HDL simulation executes generated SystemVerilog artifacts. In v0.9, the structural backend is still a skeleton, so the generated testbench emits a behavioral observable model derived from the same accepted graph and input fixture. This is a backend-validation bridge, not a tapeout proof.

## Equivalence in v0.9

Two simulations are equivalent when their normalized observable behavior matches:

- output streams
- produced output token counts
- final service states
- final RegFile states
- reference comparison status when present

Internal scheduling, local firing order, and cycle-by-cycle timing are not compared.

## Supported Observables

The normalized observable model contains:

```text
outputs
produced_output_counts
final_service_state
final_register_state
reference_final_register_state
reference_match
```

Ack tokens are compared as ordinary output stream tokens and through output counts.

## Services and State

Counter and RegFile states are compared after normalization. RegFile state is compared by register ID and value. The comparison ignores the internal order of JSON object keys.

## Trace Normalization

TNet traces and HDL traces may have different timing. v0.9 does not compare trace entries cycle by cycle. HDL output is parsed into a single observable JSON object, then compared with the TNet observable JSON object.

## HDL Simulator Discovery

The prototype currently looks for:

- `iverilog`
- `vvp`

If no HDL simulator is available, HDL execution is skipped by default and `equivalence.json` records:

```json
{
  "status": "skipped",
  "match": null,
  "reason": "no HDL simulator found"
}
```

`--require-hdl-sim` makes this condition fail the CLI command.

## Limitations

TRAMA v0.9 does not prove:

- post-synthesis behavior
- physical timing correctness
- gate-level equivalence
- metastability safety
- full asynchronous correctness
- formal equivalence between TNet and RTL

It establishes the tooling path for comparing abstract semantics and HDL-observable behavior for supported examples.
