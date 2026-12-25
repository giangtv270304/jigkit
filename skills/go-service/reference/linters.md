# Linters: common mistakes

**Lint with the repo's own config.** Repos differ: a strict `.golangci.yaml`, a smaller set, or no config (golangci-lint uses its defaults). Read the repo's config before you write code.

New code must pass that repo's lint. Do not enable more linters in an old repo inside another task, because that surfaces hundreds of errors in old code. A new repo copies `reference/golangci.yaml` to `.golangci.yaml` (strict, v2 format).

Code written for the strict config also passes a loose one. The usual mistakes under the strict config:

- `exhaustruct`: a struct literal lists every field, including empty ones (`Pagination: nil`). Exceptions: test config structs, and gframework's `Config` when a missing field has a safe default (not `postgres.Config`), with `//nolint:exhaustruct // <reason>`.
- `wsl`, `nlreturn`: a blank line before `return`, around `if`/`for` blocks next to other statements, and after a `var` declaration.
- `varnamelen`: names have at least 3 characters, except `id`, `db`, `ctx`, `err`, `v1` (the sample config adds `v2`). Write `dbTx`, `testCase`, not `tx`, `tc`.
- `mnd`: no magic numbers. Put them in a named `const`.
- `err113`: an error that callers compare is a declared `Err...` variable.
- `nilnil`: no `return nil, nil`. If it is really needed (cache miss), add `//nolint:nilnil` with a reason.
- `funlen`: at most 80 lines or 60 statements per function. `lll`: at most 130 characters per line. These are upper limits, not a reason to split a function.
- `depguard`: business packages do not import echo, `httpserver`, `repo` or `provider`; no package in `internal/` imports `internal/service`. Pass the value in or declare an interface in the business package; do not add `//nolint`. A new technical folder (`internal/<job>/`) that must call repo or provider goes on the exception list in `.golangci.yaml`.
- `tagalign`: tags are in alphabetical order and aligned. `tagliatelle`: `json` tags are camelCase, except structs for external data (see `naming.md`).
- `gci`: two import groups: the standard library, then everything else, including your own organization's modules.
- `godot`: comments end with a period.
- `ireturn`, `nonamedreturns`: return concrete types, without named results.
- `gochecknoglobals`: no global variables except `Err...`.

Check with `make lint`. The golangci-lint version must match the config format:

- The config has `version: "2"`: use golangci-lint v2.
- The config does not have that line: use v1.64.8. It cannot lint a repo that declares a newer Go than the one it was built with. On "Go language version ... is lower than the targeted Go version", tell the user; do not change the repo's config.
- No config: use v2, which runs its defaults without a file.

An old Makefile installs v1.64.8 only when golangci-lint is missing, so `make lint` can run the wrong version. Check with `golangci-lint --version`. If it is wrong, run the right one directly: `go run github.com/golangci/golangci-lint/cmd/golangci-lint@v1.64.8 run ./...` (v1) or `go run github.com/golangci/golangci-lint/v2/cmd/golangci-lint@v2.16.0 run ./...` (v2).

The sample `Makefile` runs golangci-lint and swag with `go run ...@<version>`, so each tool has the right version and is built with the repo's Go. A preinstalled tool built with an older Go breaks on a Go 1.27 repo: `swag` reports `method must have no type parameters`.
