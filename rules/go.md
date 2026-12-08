---
paths:
  - "**/*.go"
---
Before writing or changing Go in a backend service, load the `go-service` skill and copy the closest file from its `reference/` folder. The repo's own CLAUDE.md and the project's `.claude/project.md` win where they differ.

When you check whether dependencies changed, run `git diff --stat -- go.mod go.sum`. Do not open go.sum whole (Read, `cat`), because it is thousands of hash lines and every version change already shows in go.mod; grep it for one module when you need to. `go mod verify` checks its hashes. For resolved versions use `go list -m all` or `go mod why -m <module>` (skill `dependency-upgrade`).
