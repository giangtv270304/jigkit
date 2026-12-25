# Migrations

- Create one with `make migrate-create MIGRATION=<name>`. Files are `NNNNNN_<name>.up.sql` and `.down.sql`.
- Never edit a merged migration. Add a new one.
- `down.sql` reverses exactly what `up.sql` does.
- Table names are singular snake_case (`api_key`, `widget`). Every table has `id`, `created_at`, `updated_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`). Add `created_by`/`updated_by` when a person makes the change.
- Constraints live in the database: `NOT NULL`, `CHECK`, unique indexes (including partial ones such as `WHERE revoked_at IS NULL`). Code is not the only guard of correctness.
- Index names: `idx_<table>_<column>`; unique: `uniq_<table>_<meaning>`.
- A new column on a large table must allow NULL or have a DEFAULT, so old code keeps running during the deploy.
