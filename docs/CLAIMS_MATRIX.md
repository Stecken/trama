# TRAMA claims matrix

This is the normative boundary between implemented evidence and future claims.

| Claim | Current evidence | Status | Missing evidence |
|---|---|---|---|
| Source/TNet prototype executes TestCPU | sequential reference, TNet simulation, differential fuzzing | supported | broader language/workloads |
| Request-edge RTL matches arithmetic and load/store fixtures | real Icarus testbench, full register/memory checks, VCD | supported for listed fixtures | RTL PC/branch/flush control |
| Synchronous baseline is functionally equivalent | internal PC, branches, memory, state checks, VCD and synthesis | supported for public fixtures | independent external baseline review |
| Generated RTL is synthesizable | Yosys reports nonzero generic cells for both TestCPU implementations | preliminary | common technology mapping and P&R |
| Local bounded protocol properties hold | pinned Docker formal runs local harnesses with no failed assertions | supported locally/bounded | end-to-end refinement and liveness |
| Full TestCPU correctness is proven | report-only obligations remain | not supported | FORM-02 through FORM-07 |
| Physical asynchronous timing/metastability is safe | no signoff reports | not supported | PHY-01 through PHY-05 |
| TRAMA uses less energy or is better than current methods | comparison matrix rejects incompatible metrics | not supported | common-library timing/power, benchmark suite, statistics |
| Silicon-ready or production-ready | no tapeout or physical prototype | not supported | full physical validation and measured hardware |

The machine-readable verdict is `build/testcpu_comparison.json`. If it says
`inconclusive_physical_comparison`, no cell-count ratio, abstract energy ratio,
or VCD-toggle ratio may be presented as superiority.
