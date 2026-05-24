# TestCPU Pipeline Diagram

```text
Stream<Instr>
    |
    v
+--------+     +---------------+     +-------------+
| decode | --> | read_operands | --> | execute_alu |
+--------+     |   regs0 read  |     +-------------+
               +---------------+            |
                                            v
                                   +-----------------+
                                   | speculative tag |
                                   +-----------------+
                                            |
                                            v
                                   +-----------------+
                                   | commit_in_order |
                                   +-----------------+
                                            |
                                            v
                                   +-----------------+
                                   | regs0.write     |
                                   | committed only  |
                                   +-----------------+
                                            |
                                            v
                                       Stream<Ack>
```
