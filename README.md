# Social Media Automation Platform

Approved Phase 2.5 local platform with YAML settings, Pydantic validation, SQLite through SQLAlchemy, Argon2 password hashing, local CLI sessions, workspaces, projects, scoped content, JSON manifests, lifecycle validation, and audit events.

Users can belong to multiple workspaces. Workspaces isolate projects and content. Roles are owner, admin, manager, member, and viewer.

## Explicitly out of scope

This repository does **not** implement social-media uploads, OAuth, an internal HTTP API, AI generation, scheduler execution, a dashboard, or analytics collection. Social accounts are database placeholders only.

## Local job queue

The platform includes a durable SQLite job queue and local worker engine. Supported handlers are `noop`, `validate_content`, and `scan_project`; all run through a registry. Jobs use `pending`, `running`, `completed`, `failed`, `retry_wait`, and `cancelled` states. Higher priority jobs are claimed first, with FIFO ordering at equal priority. Retryable failures use capped exponential backoff and stale locks can be recovered. SQLite locking is appropriate for local workers, not distributed worker clusters.

```powershell
social-media-platform job enqueue-scan --workspace my-workspace --project my-project
social-media-platform job list --workspace my-workspace
social-media-platform worker run-once
```

## Setup and commands

Install the declared dependencies in your own Python environment, then run:

```powershell
social-media-platform setup-admin
social-media-platform login
social-media-platform workspace create --name "My workspace"
social-media-platform project create --workspace my-workspace --name "My project"
social-media-platform scan --workspace my-workspace --project my-project
social-media-platform list-content --workspace my-workspace --project my-project
```

Configuration lives in `app/config/default.yaml`. SQLite through SQLAlchemy is the operational database at `data/social_automation.db`; audit events are persisted as `AuditEvent` records. Videos scanned from a selected project’s `READY` folder remain there, and manifests include workspace/project identity.

`social-media-platform migrate-phase2` is a superuser-only, idempotent migration helper. It never silently assigns or deletes legacy media; legacy paths with media are flagged for explicit handling.

See [docs/architecture.md](docs/architecture.md) for boundaries and lifecycle rules.
