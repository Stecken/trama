# TRAMA v1.3 Synthesis and Post-Synthesis Validation

TRAMA v1.3 moves the ASIC prototype from project packaging toward synthesis-aware validation. When tools are available, the compiler can run a minimal Yosys syntax/synthesis flow over the generated ASIC project, collect reports, emit a synthesized netlist, and prepare post-synthesis observable comparison.

This is still not physical signoff. It is a reproducible front-end validation step for generated asynchronous HDL.

## Syntax Check, Synthesis, and Place-and-Route

A syntax check validates that generated HDL can be parsed and elaborated by a synthesis tool.

Synthesis transforms RTL into a lower-level netlist and can produce area/statistics reports. TRAMA v1.3 uses Yosys for this stage when available.

Place-and-route maps a synthesized netlist into physical layout with cell placement, routing, and timing analysis. TRAMA v1.3 does not perform place-and-route.

## What v1.3 Validates

TRAMA v1.3 can validate:

- generated ASIC project files exist
- Yosys can parse generated structural HDL
- a synthesis-only flow can complete
- a post-synthesis netlist can be emitted
- Yosys warnings, errors, unsupported constructs, and basic stats are captured
- post-synthesis observable simulation can be attempted when a netlist and HDL simulator are available

## What v1.3 Does Not Validate

TRAMA v1.3 does not prove:

- physical timing correctness
- bundled-data delay matching
- metastability safety
- post-layout correctness
- place-and-route quality
- silicon readiness
- full asynchronous liveness under all environments

## Post-Synthesis Netlists

When Yosys synthesis succeeds, TRAMA writes:

```text
build/<design>/asic/synth/top_synth.v
build/<design>/asic/synth/yosys.log
build/<design>/asic/synth/yosys_stats.txt
```

The netlist is treated as an experimental artifact. It may still contain abstract or behavioral pieces from the current async component library and is not a signoff netlist.

## Post-Synthesis Observable Comparison

If `--post-synth-sim` is requested and both a synthesized netlist and HDL simulator are available, TRAMA attempts to run the generated testbench against the synthesized netlist. Outputs are normalized into the same observable model used by TNet/HDL equivalence.

If prerequisites are unavailable, TRAMA writes a skipped `post_synth_equivalence.json` with a clear reason.

## Status Categories

`synthesis.json` and `post_synth_equivalence.json` use these statuses:

- `skipped`: required tool or artifact was unavailable.
- `syntax_passed`: the tool completed, but no synthesized netlist was produced.
- `synthesis_passed`: synthesis completed and a netlist was emitted.
- `post_synth_sim_passed`: post-synthesis observable simulation matched expected observables.
- `failed`: a tool failed or observables did not match.
- `inconclusive`: a result could not be classified as pass or fail.

## CLI

New flags:

```text
--synth
--require-synth
--post-synth-sim
--require-post-synth-sim
```

`--synth` implies ASIC project generation. If Yosys is unavailable, `synthesis.json` is still written with `status = "skipped"`.

`--require-synth` fails the compiler invocation unless synthesis reaches a passing status.

`--post-synth-sim` attempts post-synthesis observable simulation. `--require-post-synth-sim` fails unless that comparison passes.

## Reports

TRAMA writes:

```text
build/<design>/asic/reports/synthesis.json
build/<design>/asic/reports/post_synth_equivalence.json
```

`report.txt` includes a `Synthesis and Post-Synthesis Validation` section summarizing the selected tool, syntax/synthesis status, netlist path, post-synthesis simulation status, area/stat summary, warnings, errors, and limitations.
