# What each verification path checks

```mermaid
flowchart TD
    fixture["TestCPU program and initial state"] --> ref["Sequential interpreter"]
    fixture --> tnet["TNet simulator"]
    ref --> arch["Compare architectural state"]
    tnet --> arch
    tnet --> trace["Compare accepted output traces"]
    tnet --> cost["Count activity and estimate abstract energy"]
    rtl["Generated RTL"] --> dut["Icarus Verilog simulation"]
    dut --> trace
    rtl --> mapped["Yosys netlist simulation"]
    mapped --> trace
    rtl --> formal["Formal harness and explicit assumptions"]
    formal --> result["Proof status and cover witnesses"]
```

The state and trace comparisons exercise concrete fixtures. A formal result applies to its harness and assumptions. Weighted activity is reported in abstract units. See the [artifact guide](../ARTIFACT_EVALUATION.md) and [claims matrix](../CLAIMS_MATRIX.md).
