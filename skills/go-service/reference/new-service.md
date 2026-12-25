# A new service

1. `go mod init <module>`, then `go get github.com/andyle182810/gframework@v1.10.3` (needs Go 1.27.5).
2. Copy the frame: `main.go`, `Makefile`, `.env.example`, `golangci.yaml` (rename to `.golangci.yaml`), `internal/config/`, `internal/middleware/`, `internal/testutil/`. With an API, add `internal/service/service.go` and `errors.go`. With a database, add `internal/repo/repo.go`.
3. Replace `example.com/acme/example-service` and `example-service` with the real names everywhere, including Valkey keys.
4. **Remove what you do not use** from `main.go`, `Config` and `.env.example`: the sample `main.go` wires everything. A leftover `,required` variable stops the service from starting.
5. `go mod tidy`, `make lint`, `make test`.

A service with only workers or scheduled jobs and no API: drop the HTTP server, Keycloak and `internal/service`. Keep the metrics server, because it has the health check.
