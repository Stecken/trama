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

Run an example:

```powershell
python -m trama examples/event_pipeline.trama -o build/event_pipeline
python -m trama examples/alu.trama --entry execute -o build/alu
```

Run tests:

```powershell
python -m unittest discover -s tests
```

