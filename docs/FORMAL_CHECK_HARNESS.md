# TRAMA v1.0 Formal Check Harness

See also [FORMAL_VERIFICATION.md](FORMAL_VERIFICATION.md) for the v1.5 formal
lifecycle and [FORMAL_CONTRACTS.md](FORMAL_CONTRACTS.md) for the v1.6 primitive
contract artifacts.

TRAMA v1.0 turns emitted property obligations into a reproducible formal-check flow. A formal check is an executable attempt to discharge generated local obligations against generated monitor harnesses using an external formal tool when one is available.

The v1.0 harness is intentionally modest. It does not claim full asynchronous chip correctness. It connects documented operator obligations, generated monitor skeletons, and machine-readable check results so a build can say which obligations were checked, assumed, covered, failed, skipped, or left inconclusive.

## Emitted Obligations vs Checked Obligations

An emitted obligation is a semantic contract produced by the compiler for an operator node. Emitted obligations appear in `properties.sv`, `report.txt`, and `formal.json`.

A checked obligation is an emitted obligation that is included in the formal harness result. In v1.0, checked obligations are local contracts over abstract monitor hooks and component wrappers. They validate local monitor structure and obligation traceability rather than proving gate-level asynchronous timing behavior.

## Local Component Checking

The v1.0 scope is local component property checking. The harness focuses on operators such as:

- `map`
- `filter`
- `buffer`
- `zip/join`
- `fork`
- `drop`
- `merge`
- `commit_in_order`
- RegFile and service-call local write/read contracts where represented

Whole-design proof is deferred. TRAMA does not yet prove that every possible physical delay assignment, cell implementation, reset interaction, or post-synthesis netlist refines the source semantics.

## Assumptions, Assertions, and Covers

Obligations have a severity:

- `assert`: a property the harness attempts to prove for the local contract.
- `assume`: an environmental or semantic assumption, such as function purity or merge fairness.
- `cover`: a reachability target that helps show the harness can exercise a local event.
- `report_only`: a traceability item that is recorded but not formally proven in v1.0.

`properties.sv` preserves obligation metadata with comments containing the obligation ID, node ID, semantic version, kind, severity, and natural-language intent.

## Bounded Model Checking

The default v1.0 mode is bounded model checking. The CLI option:

```text
--formal-depth N
```

sets the bounded depth used in the generated `.sby` configuration. Deeper checks may increase confidence but do not become a full induction proof unless the backend is extended to induction mode.

## Tool Discovery

TRAMA discovers formal tools from the local environment. The preferred tool is SymbiYosys (`sby`). The harness records other discovered tools, such as `yosys` and `yosys-smtbmc`, but v1.0 selects `sby` for execution.

CLI behavior:

- `--formal` generates the formal harness and attempts a run when a supported tool is available.
- If no supported formal tool is available, `formal.json` is written with
  `status = "skipped_tool_missing"`.
- `--require-formal` makes a skipped formal run a compiler failure.
- `--formal-depth N` controls bounded-check depth.

## Formal Statuses

`formal.json` uses these statuses:

- `passed`: the selected formal command completed with a recognized pass result.
- `failed`: the selected formal command reported a failure or returned a failing exit code.
- `skipped_tool_missing`: no supported formal tool was available.
- `inconclusive`: a tool ran, but TRAMA could not classify the result as passed or failed.

## Machine-Readable Results

The compiler writes `formal.json` with:

- source file and entry function
- TRAMA version
- tools discovered
- selected tool
- bounded depth
- checked assertion obligations
- assumed obligations
- covered obligations
- report-only obligations
- failed obligations if known
- command lines run
- generated artifact paths
- limitations

## Limitations

TRAMA v1.0 formal checks are local and bounded. They do not prove:

- physical timing correctness
- metastability freedom
- post-synthesis equivalence
- full asynchronous delay-insensitive correctness
- whole-design liveness
- correctness of arbitrary standard-cell implementations

The purpose of v1.0 is reproducibility and traceability: every supported operator can be connected from documentation to obligation registry, to generated properties, to a formal harness result.

TRAMA v1.1 extends the harness with component-level targets for the async
component library, including buffer, fork, join, and merge wrappers.

TRAMA v1.6 extends the harness with generated primitive contract files,
primitive safety `.sv` files, matching `.sby` files, `contracts.json`, and
`token_accounting.json`. These files are generated even when SymbiYosys is not
installed; the result remains skipped rather than faked.
