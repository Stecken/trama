# Activity And Energy Evaluation

This page covers abstract activity. For cell-library and extracted-layout
estimates, use the [OpenROAD workflow](tooling/OPENROAD_EDA.md).

TRAMA v1.4 adds an evaluation layer over the executable TNet semantics. It is
not a gate-level power analyzer. It estimates activity from token-flow traces
and computes abstract energy units from a configurable cost model.

## Activity Terms

- Token activity: tokens consumed and produced by graph nodes during abstract
  simulation.
- Channel transaction: a token produce or consume event on a TNet channel.
- Node firing count: the number of times a node executed its semantic firing
  rule.
- Service-call count: the number of explicit effectful service requests.
- Buffer occupancy: sampled storage occupancy before and after buffer firings.
- Merge arbitration count: left/right input choices made by merge nodes.
- Idle activity: a structural estimate of unfired node slots across simulation
  steps. It is not physical idle power.
- Approximate switching activity: an abstract score combining node firings,
  channel transactions, service calls, and buffer occupancy.

## Inputs

Activity evaluation consumes `simulation.json` data produced by a traced TNet
simulation. The CLI automatically enables tracing when `--activity` or
`--energy` is requested:

```sh
python -m trama examples/minipipe.trama \
  --simulate examples/minipipe.inputs.json \
  --activity \
  --energy \
  -o build/minipipe_energy
```

If no simulation trace is available, activity evaluation fails with a diagnostic
instead of fabricating metrics.

TRAMA v1.6 also emits `token_accounting.json`. Token accounting is static rather
than trace-based, but it complements activity evaluation by identifying which
instances are conservative, duplicating, filtering, joining, merging, or
discarding. This helps explain why two designs with similar input counts can
produce different transaction and energy estimates.

## Optional VCD Support

If a VCD file is supplied to the activity layer, v1.4 can count basic signal
toggles. The default flow does not require VCD, and activity evaluation remains
valid from TNet traces alone.

```sh
python -m trama examples/minipipe.trama \
  --simulate examples/minipipe.inputs.json \
  --activity \
  --vcd build/minipipe_hdl/waves.vcd \
  -o build/minipipe_activity_vcd
```

The CLI writes `vcd_activity.json` next to `activity.json`. When the VCD is not
provided or cannot be read, `vcd_activity.json` records `status: unavailable`
with the reason instead of failing the TNet-based activity evaluation.

## Energy Model

The MVP energy model uses configurable abstract weights:

- `map_fire_cost`
- `filter_fire_cost`
- `buffer_push_cost`
- `buffer_pop_cost`
- `join_fire_cost`
- `fork_fire_cost`
- `merge_fire_cost`
- `service_call_cost`
- `regfile_read_cost`
- `regfile_write_cost`
- `commit_cost`

TRAMA computes:

- estimated total energy units
- energy per input token
- energy per output token
- energy per event
- energy per instruction for minipipe-style programs
- top contributing nodes/operators

These are abstract units unless calibrated against a real technology, layout,
or measured workload.

## Limitations

v1.4 does not claim real silicon power accuracy. It does not model physical
capacitance, voltage, glitches, post-layout parasitics, delay matching, or
metastability behavior. Future work should add VCD/SAIF parsing, calibrated
post-synthesis power estimation, and OpenROAD/OpenLane power report ingestion.
