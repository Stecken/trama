# Token And Resource Discipline Diagram

```text
Plain token
    |
    +--> map/filter/buffer/join/merge/fork/drop
    |
    +--> speculative(value)
            |
            v
       Speculative<T>
            |
            v
       commit_in_order
            |
            v
       Committed<T>
            |
            v
       RegFile.write

Rules:

- implicit fanout is rejected
- implicit discard is rejected
- implicit many-to-one merge is rejected
- RegFile write requires Committed<T>
- TestCPU x0 is fixed zero
```
