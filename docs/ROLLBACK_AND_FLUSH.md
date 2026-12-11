# Rollback And Flush

TRAMA v2.4 introduces a bounded TestCPU flush/rollback model. It is designed
to make wrong-path token cancellation explicit and auditable without claiming a
complete hardware branch recovery implementation.

In the mixed fixture, the branch at PC 3 compares the register values after
a load. Taking the branch cancels the prefetched store at PC 4.

```mermaid
flowchart TD
    branch["PC 3: Beq"] --> resolve["Retire the taken branch"]
    younger["Younger prefetch at PC 4: Store"] --> cancel["Revoke its fetch ID"]
    resolve --> cancel
    cancel --> target["Fetch PC 6 with a fresh ID"]
    target --> commit["Continue committing live IDs in order"]
```

## Terms

Speculative token:
A value in flight before the `commit_in_order` boundary. The pipeline uses
`Speculative<ExecResult>` for the result of execution and tracks a prefetched
instruction by its fetch ID.

Committed token:
A value that has crossed `commit_in_order` and may update architectural state
through an explicit service call.

Canceled token:
A wrong-path token removed by a redirect before it can commit. The simulator
records the event in its trace.

Flush boundary:
The point that generates cancellation. In the TestCPU MVP this is a taken
`Jump`, `Beq`, or `Bne` in the reference PC model.

Rollback event:
The trace record that shows which speculative wrong-path tokens were canceled
and confirms that no committed token was rolled back.

Wrong-path token:
An instruction token from the sequential fall-through path that is skipped by a
taken branch or jump in the bounded reference model.

## What Gets Canceled

For a forward taken branch or jump from `pc` to `target`, the MVP model treats
the fall-through instruction indices `pc + 1 .. target - 1` as wrong-path
speculative tokens. They are recorded in `canceled_token_trace` and do not enter
the committed writeback path.

The simulator fetches one sequential instruction ahead of retirement. When
writeback redirects the PC, it removes the queued fall-through token before
decode. The simulator records its fetch ID, PC, queue location and redirect in
`pipeline_canceled_token_trace`. Backward redirects also cancel the queued
fall-through token. A later visit to the same PC gets a new fetch ID.

## What Cannot Be Canceled

Committed values cannot be rolled back. A fixture-level `flush_events` entry
that attempts to cancel an already executed/committed PC is rejected.

Canceled speculative values cannot commit. The simulator rejects a token marked
with `canceled: true` if it reaches `commit_in_order`.

Architectural state can only change after commit. RegFile and MemoryService
writes still require committed values. The simulator uses fetch IDs to check
that a canceled prefetch has no commit and that writeback follows the commit of
the same instruction.

## Traces

`simulation.json` may include:

- `flush_trace`
- `rollback_trace`
- `canceled_token_trace`
- `pipeline_canceled_token_trace`
- `architectural_state_safety`

`report.txt` includes a `Flush/Rollback` section when any of those traces are
present.

## Obligations

- `CANCELED_TOKEN_CANNOT_COMMIT`
- `COMMITTED_TOKEN_CANNOT_ROLLBACK`
- `FLUSH_REACHES_SPECULATIVE_TOKENS`
- `ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT`

The formal obligations remain report-only. The reproduction runs three
programs through TNet and RTL and compares each retirement. The mixed fixture
exercises two canceled stores and verifies the values of the stores that
retire. The hardware flush network and pipeline proofs remain open.

## Limitations

- No branch prediction.
- No hardware instruction fetch queue.
- No physical broadcast/timing proof for a flush network.
- No unbounded liveness or fairness proof.
- No claim of full CPU correctness.

## Future Work

Future versions should connect this trace model to explicit graph-level flush
operators or a rollback service, then add bounded formal checks for cancellation
reachability and architectural state safety.
