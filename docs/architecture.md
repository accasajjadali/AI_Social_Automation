# Architecture

## Product boundary

The project is a local Windows desktop application plus a local CLI. SQLite is
the operational store. It is not an internet-facing service, cloud deployment,
or distributed worker system.

The core local workflow is media import and management, editing-project
persistence, timeline/subtitle/audio planning, render planning, and local
publishing preparation. Workspaces own projects, content, accounts, and
permission-scoped records.

## Composition roots

Two composition roots currently exist for different surfaces:

- `app/services/container.py:ServiceContainer.build()` builds the established
  local CLI service graph. It initializes additive SQLite schema support and
  legacy platform/upload services.
- `app/application/composition.py:compose_application()` builds injected
  desktop controllers and presentation services. It is intentionally testable
  and does not let widgets create repositories, sessions, credential providers,
  or adapters.

The Stage 7 desktop bootstrap bridges these roots for a local/offline desktop
runtime. It is deliberately not a replacement for a future approved live
credential or platform-adapter composition.

## Desktop boundaries

- `app/application/` contains Qt-free controllers, state, lifecycle, and
  orchestration.
- `app/gui/` renders injected controller state and forwards user actions.
- `app/domain/` contains immutable validated values and editing models.
- `app/repositories/` contains persistence boundaries.
- `app/database/` contains SQLAlchemy models and additive SQLite initialization.

Publishing widgets render immutable state only. They must not receive raw
credentials, create sessions, invoke platform SDKs, or make network calls.

## AI provider foundation

Stage 9 adds one injected `AiEngine` to the desktop composition root. Future
metadata, subtitle, hook, SEO, and image-prompt features must use its
`AiProvider` protocol rather than importing a vendor SDK. The desktop ships
with a deterministic local Mock provider only. OpenAI, Gemini, Claude, Grok,
DeepSeek, and Ollama are registered status-only placeholders with no client,
SDK, credential lookup, or network behavior. The AI Providers page is
read-only and exposes safe provider state, never keys or prompt history.

## Stage 10 metadata assistance

Stage 10 composes a workspace-bound `ChannelProfileRepository` and
`ChannelProfileService` through the existing desktop bootstrap. The same
repository is injected into `MetadataGenerationService` with the already
composed `AiEngine`; GUI pages receive those abstractions and never create
sessions, providers, engines, or credentials. Schema-v2 is additive and
creates a secret-free `channel_profiles` table with a migration-ledger entry.

`MetadataRequest` and `MetadataResult` are typed contracts. Platform rules and
prompt construction are deterministic and local. The service is the only
Stage 10 generation caller and uses `AiEngine`, whose offline Mock is the only
functional provider. The Metadata Studio uses a Qt worker to keep generation
off the GUI thread, ignores cancelled or late work, and keeps user-entered and
manually edited data intact on error.

## Publishing and platform status

Stage 6 provides secret-safe publishing values, fake credentials, fake platform
adapters, local schedules, a persistent publishing queue, retry/cancellation,
and Qt-free orchestration. It is designed for deterministic offline testing.

The older YouTube service contains a Google-client upload path; it remains a
separate legacy/CLI-oriented implementation and requires external configuration.
Facebook and Instagram publication boundaries intentionally report that clients
are not configured. TikTok's transport boundary intentionally raises
`NotImplementedError`. The normal supported desktop workflow is offline; one
separately authorized private YouTube pilot has safe local evidence but did not
bind a live adapter into normal composition or enable general publishing.

## Persistence and recovery

`create_database()` calls SQLAlchemy metadata creation and performs narrowly
scoped additive SQLite compatibility updates for deployed legacy schemas.
Stage 7 adds a forward-only migration ledger plus local secret-free
backup/restore and diagnostics services. Queue rows provide local recovery and
stale-attempt protection; this is appropriate for one local installation, not a
cluster.

## Security and diagnostics

Authentication and local sessions are installation-local. Existing credential
services must be treated as sensitive local state. Raw tokens, API secrets,
cookies, and passwords must not appear in queues, UI state, logs, manifests,
audit details, or source control.

Audit events persist structured local records. Rotating diagnostic logging,
backup, restore, and formal support operations are local-only and exclude
credentials and user media by default.

Desktop publishing connection metadata is secret-free. See
[`credential-storage.md`](credential-storage.md) for the safe-unavailable
storage policy, lifecycle boundaries, and explicit legacy migration posture.

Local backup, restore, diagnostics, logging retention, and migration policy are
documented in [`operations.md`](operations.md). These operations remain local
and exclude credential material and user media by default.
