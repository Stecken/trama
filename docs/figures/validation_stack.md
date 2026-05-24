# Validation Stack Diagram

```text
TestCPU fixture
    |
    +--> sequential reference interpreter
    |
    +--> TNet simulator
            |
            +--> reference_match
            +--> activity.json / energy.json
            +--> HDL observable expectations

Generated HDL
    |
    +--> HDL simulation equivalence
    +--> Yosys synthesis validation
    +--> local formal harnesses
```
