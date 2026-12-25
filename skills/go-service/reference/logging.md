# Logging

Goal: find a failure in Grafana/Loki without reading the code. A detailed log has enough fields to filter on, not many lines. Extra lines slow Loki down and bury the one you need.

## How to write a log line

- Use `h.log` (the logger from `ExecuteStandardized`, which carries `handler`). Outside handlers, take a `zerolog.Logger` through the constructor. Do not use the global `log.Info()` in business code.
- gframework (checked up to v1.10.3) does not put `request_id` in `h.log`. The service needs the `ContextLogger` middleware right after `middleware.RequestID`: copy `internal/middleware/context_logger.go`. Without it, handler logs cannot be filtered by `request_id`. Check that the repo has it before you write logs.
- `main.go` sets `zlog.Logger = logger` (`github.com/rs/zerolog/log`), because gframework writes request and error logs through that global logger. Without it those lines have no `service` key.
- Logs are single-line JSON on stdout. No `ConsoleWriter` in real environments, because the collector reads `level` from the JSON.
- Keys are snake_case: `.Str("widget_id", id).Int("tenant_id", tenantID)`.
- `Msg` is lowercase, short, and in the past tense for events: `"widget created"`, `"cache get failed"`. Hints for operators go in `Msg`, not in a comment.
- Write the chain on one line when it has at most 2 fields (`Err` counts as one) and fits in 100 characters. Otherwise put one call per line, with the dot at the end of the previous line. Do not mix the two.
  ```go
  h.log.Info().Str("widget_id", id).Msg("widget renamed")

  h.log.Error().
  	Err(err).
  	Str("widget_id", id).
  	Int("tenant_id", tenantID).
  	Str("label", label).
  	Msg("widget rename failed")
  ```
- Order: `Err(err)` first, then ids (`tenant_id`, `widget_id`...), then other fields, `Msg` last.

## Where to log

| Where | Level | Required fields |
|---|---|---|
| Each HTTP request | written by gframework, do not add your own | |
| Errors: only in the layer that handles them | Error or Warn | `Err(err)` and every id at hand |
| Each external call (provider, another service) | Info when done; Warn or Error on failure | `provider`, `op`, `http_status`, `duration_ms`, `attempt` |
| Important data changes: create, status change, revoke, money movement | Info | the object's id and its new state |
| Decisions that change the result: skipped step, chosen route, retry | Info or Warn | `reason` and the data behind the decision |
| Background jobs and workers: start, done, failed | Info or Error | `task_id`, `attempt`, `duration_ms` |
| Service startup | Info | non-secret config: port, level, flags |

Do not log:

- Every successful read.
- Each item of a loop at Info level.
- Inside repo functions. The repo wraps the error (`fmt.Errorf("failed to get user: %w", err)`) and returns it.
- The same error in several layers.

Errors a handler returns depend on the gframework version in `go.mod`:

- **v1.10.0 and later:** gframework logs each error once, 4xx as Warn and 5xx as Error, with `handler`, `path`, `status_code`, `request_id` and the original error. The handler does not log it again. If you need an id that is not in `path`, add it while wrapping: `fmt.Errorf("failed to charge order %s: %w", orderID, err)`.
- **Below v1.10.0:** gframework does not log it. The handler logs 5xx errors exactly once, just before it returns `httpserver.InternalError`. A 4xx caused by the caller's input is a Warn, or not logged.

## Levels

- **Error**: the request failed because of us, or someone must act. Every Error line should deserve an alert.
- **Warn**: unusual but handled: an external 4xx, a retry, a skipped step.
- **Info**: the business events in the table above.
- **Debug**: details for an investigation, such as a masked payload or intermediate values. Off in production through `LOG_LEVEL`, turned on briefly when needed.

## Shared field keys

Use these exact names in every repo, so one Loki query works for every service.

| Key | Meaning |
|---|---|
| `request_id` | set by the `ContextLogger` middleware. Must follow into goroutines and background jobs |
| `tenant_id` | the tenant's numeric id |
| `user_id` | the user's public UUID, the id used by APIs and other services |
| `user_db_id` | the user's numeric database id, when needed. Never log it as `user_id` |
| `provider`, `op` | provider name in lowercase; operation name, for example `submit_kyc` |
| `order_id`, `task_id`, `session_id` | the object's id |
| `duration_ms` | an integer (`.Int64("duration_ms", d.Milliseconds())`), not a string such as `"1.2s"` |
| `reason` | why a decision was made, short snake_case: `missing_fields`, `provider_disabled` |

A repo that already uses camelCase keys keeps them, with the same meaning: `userId`, `durationMs`.

## Goroutines and background jobs

- Pass in a logger that already has `request_id`, or take it from the context with `zerolog.Ctx(ctx)`. Do not use the struct's base logger, which has no `request_id`.
  ```go
  log := zerolog.Ctx(reqCtx).With().Str("user_id", userUUID).Logger()
  bgCtx := log.WithContext(context.WithoutCancel(reqCtx))
  go h.notifier.Send(bgCtx, userUUID)
  // inside: zerolog.Ctx(ctx).Info().Msg("notification sent")
  ```
- For a taskqueue job, put `request_id` in the payload and let the worker add it back to its logger.
- One API call and all the background work it starts can then be found with one `request_id`.

## Searching in Grafana (Loki)

- The only labels are `service` and `level`. Never use an id as a label: each new value creates a new stream and slows Loki down.
- Filter ids through JSON:
  - `{service="<svc>", level="error"} | json`
  - `{service="<svc>"} | json | user_id="<uuid>"`
  - `{service=~".+"} | json | request_id="<id>"`: follow one request across services.

## Never log

- Secrets, full API keys, tokens, the `Authorization` header, passwords, card numbers.
- Personal and KYC data: name, email, phone, date of birth, document numbers, address, images. Identify a user by `user_id`.
- Request or response bodies that contain any of the above.
- Raw error strings or bodies from external systems, which may contain user data. Log only the error code, `http_status` and a message with the data removed.
