# TestCPU instruction pipeline

```mermaid
flowchart TD
    instr["Instruction token and fetch ID"] --> decode["Decode"]
    decode --> read["Read operands from regs0"]
    read --> exec["Execute ALU, memory or control operation"]
    exec --> spec["Tag result as speculative"]
    spec --> commit["Commit the oldest live fetch ID"]
    commit --> wb["Apply the committed effect"]
    wb --> ack["Return Ack"]
    wb -->|Taken redirect| cancel["Cancel the younger prefetch and redirect the PC"]
```

The operand stage reads architectural registers. Writeback applies the committed register or store effect. A second fetch of a previously canceled PC receives a fresh ID. See [rollback and flush](../ROLLBACK_AND_FLUSH.md) and the [commit-window induction](../FORMAL_COMPLETENESS_PLAN.md#tnet-commit-and-cancellation-induction).
