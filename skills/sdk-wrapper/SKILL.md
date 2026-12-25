---
name: sdk-wrapper
description: Conventions for an SDK that wraps an HTTP API, in Go or TypeScript. Use when creating an SDK, adding or changing an endpoint, or keeping SDKs in sync across languages.
---

# sdk-wrapper

Copy the structure from `reference/go` or `reference/ts`. Fill in `api-spec.md` first (sample: `reference/api-spec.example.md`). If something is missing, ask; do not guess.

- One flat package, one file per endpoint. File names and the endpoint list are the same in every language.
- Every request goes through one `execute` function with a timeout. Keep dependencies to a minimum.
- Sign the exact bytes you send: encode the body once, sign it, then send that same result. All languages share `signature-vectors.json`.
- Money is a decimal string. An unknown enum value from the server must not break the response.
- One error type with the status, error code, request id and raw body.
- Each endpoint has a success test and an error test against a fake server. Never call production.
- Public types and functions have a short doc comment, because it is the product's documentation.
- Renaming a function breaks the SDK's users. The README must match the current names (sample: `reference/README.example.md`).
- Do not publish until I say so.
