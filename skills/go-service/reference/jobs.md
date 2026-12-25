# Background and scheduled jobs

## Queue

Use `gframework/taskqueue`. Samples: `internal/job/send_receipt.go` and `newReceiptQueue` in `main.go`.

What `taskqueue` does **not** do for you (read from the v1.10.3 source):

- **It does not retry a failed job.** If `Execute` returns an error while the service is running, the task is removed. For work that must not be lost (money, order status), store the state in the database and have a scheduled job pick it up again. Do not rely on the queue alone.
- **It does not reclaim unfinished tasks by itself** when the service crashes or stops midway. Something must call `RecoverStale`. Sample: `internal/scheduler/recover_receipts.go`.
- **It does not prevent a second run.** An unfinished task runs again, even if the previous run had already sent its result. The job must tolerate that: send a fixed id to the receiver, or check the state in the database first.
- **It does not keep two payloads for one `Task.ID`.** The later payload overwrites the earlier one. `Task.ID` must be unique per piece of work, for example the order id.

`RecoverStale` has two traps. Both make a healthy job run one more time:

- **A task's age counts from the moment it leaves the queue, including the wait for a free worker.** So `staleAfter` must be greater than `(buffer / workers + 2) x maximum run time`. The defaults are buffer 100, 10 workers, 30 seconds, which means more than 6 minutes. The sample sets `WithBufferSize(1)` so that 2 minutes is enough.
- **When two instances of the service call it together, a task is queued twice.** Wrap it in a `gframework/distlock` lock.

Writing a job:

- The payload holds only ids and `request_id`. The job reads the latest data from the database. Never put personal data or secrets in the payload.
- The job returns a plain `error` and calls the same business package as the endpoint. Do not copy the rule.
- The job logs one line when it finishes or fails, with `request_id`, `task_id`, `duration_ms`. `taskqueue` also logs "Task failed", but without `request_id`.
- Tell a real failure from a shutdown (`ctx.Err()` is `context.Canceled`). On shutdown the task will run again, so do not tell the operator to do it by hand.
- When a handler enqueues work, use `context.WithoutCancel` with a timeout, so a client disconnect does not lose the work.
- The queue key starts with the service name (`example-service:send_receipt`), because several services may share one Valkey.
- Handlers take the queue through the `TaskQueue` interface in `service.go`, so tests can use a fake.

## Scheduled jobs

Sample: `internal/scheduler/recover_receipts.go`. Register it in `main.go` with `runner.WithCoreService`.

- One job per file. `Start` runs once at startup, then repeats with `time.Ticker` until the context is cancelled.
- Wrap each run in `distlock.TryWithLock`, so two instances do not work at the same time. Give the run a timeout no longer than the lock's lifetime.
- When a run fails, log it and wait for the next one. Do not return the error from `Start`, because that stops the whole service.
- The lock can expire midway, so work that touches money must still be safe to run twice.

## Results from external systems

A 4xx from a provider means rejected. A 5xx or a timeout means **unknown outcome**: the other side may have done it. Keep the two apart, like `ErrRejected` and `ErrUnknownOutcome` in `internal/provider/notifier/client.go`. With money and an unknown outcome, look up the status; do not refund and do not resend with a new id.
