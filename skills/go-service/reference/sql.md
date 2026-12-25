# Repo and SQL

- `PostgresRepo` holds `db *postgres.Postgres`. One public method per file.
- SQL is written by hand in a `query` const with `$1..$n` parameters. Never concatenate user values into SQL. Concatenate only fixed conditions, like `list_widgets.go`.
- No `SELECT *` and no `RETURNING *`. Use a `<table>Columns` const right below the table's struct; it lists every `db` tag of that struct.
- Reads: `pgxscan.Get` (one row), `pgxscan.Select` (many rows).
- A function that creates a row takes an `XParams` struct, like `CreateWidgetParams`.
- A filtered list has an `XFilter` struct, a `COUNT(*)` with the same conditions, a fixed `ORDER BY`, and `LIMIT/OFFSET`.
- Writes that must succeed or fail together use `r.db.WithTransaction(ctx, func(ctx context.Context, dbTx pgx.Tx) error {...})`, or one SQL statement with CTEs (for example rotating an API key: disable the old one and create the new one). Lock rows you are about to change with `SELECT ... FOR UPDATE`.
- Filter by tenant in the `WHERE` (`tenant_id = $1`), never after reading.
- The repo may use a cache (for example an API key by its hash). After a successful write, delete that key from the cache.
