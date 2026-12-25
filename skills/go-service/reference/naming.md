# Names

The case depends on where the name goes:

| Where it goes | Case | Example |
|---|---|---|
| Requests and responses of our own API: `json`, `param`, `query` tags of `XRequest`/`XResponse` | camelCase | `tenantId`, `pageSize`, `/users/:userId` |
| Data sent to or received from outside (provider, another service, third-party webhook) | exactly what they use | a provider's `partner_id`, `session_id` |
| Everything internal: database columns and tables, `db` tags, SQL, log keys, Redis keys, Go file names | snake_case | `tenant_id`, `api_key`, `.Str("widget_id", id)` |
| Environment variables | upper SNAKE_CASE | `POSTGRES_URL` |

- A live API keeps its current names, even snake_case ones (for example an old route with `:user_id`). Renaming breaks its callers. Only new APIs follow the table.
- Structs for external data live in `internal/provider/<name>/` (or `internal/psp/<name>/`). When `tagliatelle` complains there, add `//nolint:tagliatelle // <provider> API uses snake_case`.
