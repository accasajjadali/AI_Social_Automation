# YouTube publishing adapter pilot

The Stage 7 YouTube adapter is an injected transport boundary with deterministic
offline tests. It has no bundled HTTP client, no browser launch, no OAuth flow,
and no default network path. Desktop composition leaves publishing dispatch
disabled and does not inject this adapter.

## Required before any manual live validation

An owner must separately approve and provide: a Google Cloud project with the
YouTube Data API enabled; an OAuth consent screen; approved redirect URIs and
scopes; an authorized controlled test user/channel; quota and data-retention
review; an approved Windows secret store; and a documented opt-in private-video
smoke procedure. No value from that setup belongs in this repository, tests,
logs, support bundles, SQLite rows, queue payloads, or UI state.

## Adapter behavior

The adapter validates local supported media and title/privacy metadata, resolves
an opaque credential reference only at the adapter boundary, verifies the
authenticated channel against the configured channel identity, and sends an
idempotency key derived from the durable publication attempt. Its transport
contract supports resumable chunks, safe progress events, completion, and local
cancellation. Remote IDs are stored only as safe identifiers; raw responses,
authorization headers, and exception text are not persisted.

Transport failures are mapped to fixed safe codes. Temporary service/rate-limit
failures are retryable; authorization and invalid/rejected requests require
user action. A real transport remains unavailable until the external approvals
above are in place. The legacy YouTube CLI service is separate and does not make
this desktop pilot live-ready.
