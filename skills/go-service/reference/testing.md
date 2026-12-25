# Tests

- Business packages (`internal/pricing`): plain Go table tests, no database, no fakes. Every branch of a rule is tested here; a handler test needs one case per status it returns.
- Jobs: call `Execute` directly with a task from `New...Task`, a real database and a fake provider (`internal/job/send_receipt_test.go`).
- Provider clients: `httptest.NewServer`, checking the path, the body and the returned errors (`internal/provider/notifier/client_test.go`).
- Repo and handler tests run on real Postgres in Docker: `testutil.NewPostgres(t)` (copy `reference/internal/testutil/postgres.go`). The helper runs every migration. These tests are skipped by `go test -short`.
- External providers (KMS, card issuer, KYC...) are called through an interface in `internal/provider/<name>`. Tests use a hand-written fake, not a mock library.
- The test package is `<pkg>_test` (linter `testpackage`). Every test and subtest calls `t.Parallel()`.
- One Postgres per top-level test function. Its subtests share that database, so each uses its own data (its own tenant id).
- Handler tests: `gtestutil.SetupEchoContext`, then `httpserver.Wrapper(svc.X)(ctx)`. Take the status from `*echo.HTTPError` or `rec.Code` (see `statusOf` in the samples). Use a table test when cases differ only in data.
- Assert with `if ... { t.Errorf/Fatalf("got %v, want %v") }`, on what the caller sees: status, body, database rows, returned errors.
- Each new endpoint has at least: one success, one caller error, and a wrong-tenant case when the data belongs to a tenant.
