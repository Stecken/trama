# Token ownership and architectural writes

```mermaid
flowchart LR
    input["One input token"] --> fork["Explicit fork"]
    fork --> a["Copy A"]
    fork --> b["Copy B"]
    a --> drop["Explicit drop"]
    b --> map["Pure computation"]
    map --> spec["Speculative result"]
    spec --> commit["commit_in_order"]
    commit --> value["Committed result"]
    value --> write["RegFile.write"]
```

Each edge has one consumer. In this example the fork accounts for two copies, the drop consumes one copy and the remaining result crosses the commit boundary before a register write. Multiple producers require an explicit merge policy. TestCPU also keeps x0 fixed at zero. See [linear token discipline](../LINEAR_TOKEN_DISCIPLINE.md) and [effects and services](../EFFECTS_AND_SERVICES.md).
