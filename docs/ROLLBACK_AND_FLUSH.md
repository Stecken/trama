# Rollback And Flush

TRAMA v2.4 introduces a bounded TestCPU flush/rollback model. It is designed
to make wrong-path token cancellation explicit and auditable without claiming a
complete hardware branch recovery implementation.

## Terms

Speculative token:
A value that has been produced by execution but has not crossed the
`commit_in_order` boundary.

Committed token:
A value that has crossed `commit_in_order` and may update architectural state
through an explicit service call.

Canceled token:
A speculative wrong-path token that a flush prevents from committing. In v2.4
this is represented as token metadata and trace entries, not a new source
language type.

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

Backward branches and loops remain bounded by `max_steps`; v2.4 does not model
a real speculative fetch queue for them.

## What Cannot Be Canceled

Committed values cannot be rolled back. A fixture-level `flush_events` entry
that attempts to cancel an already executed/committed PC is rejected.

Canceled speculative values cannot commit. The simulator rejects a token marked
with `canceled: true` if it reaches `commit_in_order`.

Architectural state can only change after commit. RegFile and MemoryService
writes still require committed values.

## Traces

`simulation.json` may include:

- `flush_trace`
- `rollback_trace`
- `canceled_token_trace`
- `architectural_state_safety`

`report.txt` includes a `Flush/Rollback` section when any of those traces are
present.

## Obligations

- `CANCELED_TOKEN_CANNOT_COMMIT`
- `COMMITTED_TOKEN_CANNOT_ROLLBACK`
- `FLUSH_REACHES_SPECULATIVE_TOKENS`
- `ARCH_STATE_ONLY_CHANGES_AFTER_COMMIT`

These are report-only in formal v2.4. They are enforced or checked by the
abstract simulator and reference traces. Full hardware flush-network and
pipeline-level SVA proof is deferred.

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
