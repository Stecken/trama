# TRAMA Compilation Flow Diagram

```text
.trama source
    |
    v
parser / source checks
    |
    v
TNet graph
    |
    +--> tnet.json / graph.dot / report.txt
    |
    +--> properties.sv with traceable obligations
    |
    +--> SystemVerilog + async component library + tb.sv
    |
    +--> ASIC/Yosys project package
    |
    +--> formal harness files
```
