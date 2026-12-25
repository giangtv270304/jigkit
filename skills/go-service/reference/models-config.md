# Structs, config, main

- A struct used only to read and write the database (only `db` tags) lives in the `repo` package, in the main query file of its table (`get_widget.go`). Other files use it as `repo.Widget`. Do not create `internal/model` for these.
- A struct with both `json` and `db` tags (for example cached as JSON, or read from a JSON column) lives in `internal/model/<name>.go`.
- Never return a table struct from an API: convert it to an `XResponse` (`toWidgetResponse`).
- Do not create a file for something small: a column list, a table struct, a shared response, a converter, a helper of a few lines. Put it in the file that uses it most. A new file is for a new public repo function, a new endpoint or a business rule.
- Nullable columns are pointers: `*time.Time`, `*string`. Money is `decimal.Decimal`.
- Config is one struct, grouped by part (HTTP, metrics, Postgres, Valkey, Keycloak, providers). Each field has `env` and `envDefault`. Secrets and required URLs use `,required` and have no default. Every new variable is in `.env.example`.
- `main.go` follows `reference/main.go`: `main` calls `run`; `run` creates config, clients, repo and service; then `runner.New(...).Run()`, where Postgres and Valkey are `WithInfrastructureService` (stopped last) and the server, queues and scheduled jobs are `WithCoreService`. Each client has a `newXClient(cfg)` that returns `(client, error)`. Routes live in `registerRoutes`.
- **Trap:** gframework's `postgres.New` overrides pgx defaults. `HealthCheckPeriod: 0` makes the program panic (`non-positive interval for NewTicker`). Always fill in every field of `postgres.Config`.
