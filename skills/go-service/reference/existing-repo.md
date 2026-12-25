# Working in a repo that already has code

- Keep the repo's folder structure. Apply `SKILL.md` to new code only. Do not move old files or rewrite old code to match the skill unless the user asks.
- Do not upgrade gframework, Go or golangci-lint inside another task.

## Follow the repo's style

Three conventions follow **the majority of the code in that repo**, so one repo does not mix two styles: log keys, how "not found" is reported, and how errors are wrapped. For example, a repo may use camelCase keys, return `(nil, false, nil)` and wrap errors briefly (`"get card: %w"`). Check the repo's `CLAUDE.md`, or count with grep (`grep -rc 'nil, false, nil' internal/repo`). State the choice at handover.

The majority does not override a ban: new code still never lets `pgx.ErrNoRows` leave the repo package and never returns `err.Error()` to the caller.

## Repos that use `baseHandler`

Do not add fields to `baseHandler`. A new endpoint has its own struct and takes only what it uses.

Exception: when the endpoint needs a rule that is already a method of `baseHandler` (card eligibility, fee calculation), embed `baseHandler` like the handlers next to it. Do not copy the rule, because the two copies will drift apart.

## Repos that return `(nil, false, nil)`

There is no error to pass to `toHTTPError`, and passing `nil` gives a 500. Declare the error in `service/errors.go`:

```go
if !found {
	return nil, toHTTPError(errCardNotFound)
}
```

## gframework below v1.10.0

gframework does not log the error a handler returns. The handler logs 5xx errors itself, exactly once:

```go
func (h *CreateCardHandler) fail(err error) *echo.HTTPError {
	httpErr := toHTTPError(err)
	if httpErr.Code >= http.StatusInternalServerError {
		h.log.Error().Err(err).Msg("create card failed")
	}

	return httpErr
}
```

`Handle` then writes `return nil, h.fail(err)`.

Below v1.7.0 there is no `httpserver.ErrorResponse`: use `{object} echo.HTTPError` in swag.
