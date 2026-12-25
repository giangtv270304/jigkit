---
name: go-service
description: Team conventions for Go backend services, including SQL and migrations. Use before writing or changing any .go or .sql file in a service.
---

# go-service

Copy the closest sample in `reference/`. In a repo that already has code, keep its structure and read `reference/existing-repo.md`.

## Structure

- `internal/service`: handlers, one file per endpoint. `internal/repo`: the only place with SQL. `internal/config`: the only place that reads environment variables. `internal/provider/<name>`: external systems.
- Business rules live in their own package, which does not import HTTP, repo or provider code. One such package per service, one file per concept.
- `Handle` reads like a table of contents. Extract a function when it is a decision with a name, not because the code is long.
- At most 4 parameters besides `ctx`; beyond that use an `XParams` struct.
- No comments that restate the code.

## Errors, money, tenant

- Wrap errors with `%w`. Only `toHTTPError` turns errors into HTTP, and it never exposes `err.Error()`. Errors that callers compare are declared as `ErrX`.
- Money arrives as a `string` and is computed with `decimal.Decimal`. An endpoint that creates an order or moves money has an `idempotencyKey` with a unique index.
- The tenant comes from the token and is always in the `WHERE`.
- Log each error once. Never log secrets or personal data.

## SQL and migrations

- No `SELECT *`. Writes that must succeed together share a transaction.
- Never edit a merged migration. Add a down migration, or say why it cannot be reversed.
- Old and new code run together during a deploy: add the new column, write both, backfill in batches, switch reads, then drop the old column.
- Create indexes on live tables with `CONCURRENTLY`, outside a transaction.

## Tests

Test repos and handlers against real Postgres, and external systems with a hand-written fake. Each endpoint has at least: success, bad input, wrong tenant. At the end run the repo's lint, and regenerate the API docs if a handler changed.

## Read when needed, in `reference/`

New service: `new-service.md`. Background and scheduled jobs: `jobs.md`. Logs: `logging.md`. SQL: `sql.md`. Migrations: `migrations.md`. Names: `naming.md`. Structs, config and `main.go`: `models-config.md`. Tests: `testing.md`. Lint errors: `linters.md`.
