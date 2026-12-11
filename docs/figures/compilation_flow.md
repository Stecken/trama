# From source to verification artifacts

```mermaid
flowchart TD
    source[".trama source"] --> front["Parse and type-check the entry function"]
    front --> tnet["Lower to a TNet graph"]
    tnet --> inspect["tnet.json, graph.dot and report.txt"]
    tnet --> sim["Simulate tokens and service state"]
    tnet --> hdl["Emit top.sv and async_components.sv"]
    tnet --> contracts["Emit properties.sv and formal harnesses"]
    hdl --> bench["Drive the DUT with tb.sv"]
    hdl --> synth["Synthesize a netlist with Yosys"]
```

TNet is the common input to the simulator and the hardware backend. With a fixture, the driver can compare transactions observed at the DUT ports with the TNet results. See the [compiler guide](../SOURCE_COMPILER.md) and [HDL equivalence guide](../HDL_SIMULATION_EQUIVALENCE.md).
