# Synthesis and post-synthesis validation

The compiler runs Yosys on the generated ASIC project, captures tool reports,
and emits a synthesized netlist. For supported fixtures it can replay the
same DUT transaction checks against that netlist. The separate
[OpenROAD workflow](tooling/OPENROAD_EDA.md) covers physical validation.

## Syntax Check, Synthesis, and Place-and-Route

A syntax check validates that generated HDL can be parsed and elaborated by a synthesis tool.

Synthesis transforms RTL into a lower-level netlist and produces statistics.
TRAMA uses Yosys for this stage.

Place-and-route maps cells into a physical layout and extracts timing. The
[layout runner](tooling/OPENROAD_EDA.md) produces those artifacts for supported designs.

## Synthesis evidence

The synthesis flow validates these points.

- generated ASIC project files exist
- Yosys can parse generated structural HDL
- a synthesis-only flow can complete
- a post-synthesis netlist can be emitted
- Yosys warnings, errors, unsupported constructs, and basic stats are captured
- post-synthesis observable simulation can be attempted when a netlist and HDL simulator are available

Timing, layout, and liveness evidence have their own scope in the
[claims matrix](CLAIMS_MATRIX.md).

## Post-Synthesis Netlists

When Yosys synthesis succeeds, TRAMA writes:

```text
build/<design>/asic/synth/top_synth.v
build/<design>/asic/synth/yosys.log
build/<design>/asic/synth/yosys_stats.txt
```

The netlist is treated as an experimental artifact. It may still contain abstract or behavioral pieces from the current async component library and is not a signoff netlist.

## Post-Synthesis Observable Comparison

With `--post-synth-sim`, a supported fixture drives the synthesized netlist and
the checker compares observed words with TNet. Give the compiler `--simulate`
with an input fixture to request a comparison. The
[HDL equivalence guide](HDL_SIMULATION_EQUIVALENCE.md) states the covered data
and service cases.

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
