# TRAMA Prototype

This repository contains the initial specification and a small executable
prototype for TRAMA, the Typed Resource Asynchronous Mesh Architecture.

The prototype is intentionally narrow. It parses an MVP source subset, lowers
stream pipelines into a typed dataflow graph, runs basic structural checks, and
emits early compiler artifacts:

- `tnet.json`
- `graph.dot`
- `report.txt`
- `top.sv`
- `properties.sv`
- `tb.sv`

The normative operator contract for v0.1 is in
[docs/OPERATOR_SEMANTICS.md](docs/OPERATOR_SEMANTICS.md). The supported
operators are intentionally limited to `map`, `filter`, `buffer`, and
`zip`/`join`.

The v0.2 linear resource discipline is in
[docs/LINEAR_TOKEN_DISCIPLINE.md](docs/LINEAR_TOKEN_DISCIPLINE.md). The compiler
rejects implicit fanout, implicit discard, and implicit many-to-one merges in
TNet graphs.

Run an example:

```powershell
python -m trama examples/event_pipeline.trama -o build/event_pipeline
python -m trama examples/alu.trama --entry execute -o build/alu
```

Run tests:

```powershell
python -m unittest discover -s tests
```
