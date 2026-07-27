# Architecture

The platform is local-first and CLI-driven. SQLite through SQLAlchemy is the operational database. Users authenticate with Argon2 password hashes and a local session file containing only the active user ID. This is local-installation authentication, not internet-facing security.

Workspaces own memberships, projects, social-account placeholders, and content. Permissions are enforced by services: owner/admin manage members; manager manages projects/accounts/content; member manages project content; viewer is read-only. Projects use `content/workspaces/<workspace>/projects/<project>/` lifecycle folders. JSON manifests are exports only.

Lifecycle remains `READY -> SCHEDULED -> POSTED`, with `READY -> FAILED`, `SCHEDULED -> FAILED`, and `FAILED -> READY`. There is no internal HTTP API, OAuth, platform upload, scheduler execution, dashboard, analytics, or AI execution. Social accounts are placeholders for future OAuth.

`migrate-phase2` is superuser-only, creates an explicit migration workspace/projects idempotently, preserves database records, and flags legacy media paths rather than assigning or deleting media automatically.

## Queue and workers

`jobs` is a SQLite table. A worker claims the highest-priority eligible pending job by conditionally changing it to running in a transaction, which prevents a second local worker from claiming the same record. Failed retryable work becomes `retry_wait` using capped exponential backoff; maintenance promotes due jobs, and stale locks are recovered after the configured timeout. Workers use only the registered `noop`, `validate_content`, and `scan_project` handlers. Future scheduler and upload job names are documented only; neither scheduler execution nor platform uploads exist.
