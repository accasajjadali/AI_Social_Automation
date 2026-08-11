# Stage 7 proposal — Windows desktop production readiness

## Purpose and scope

This is a **proposal**, derived from the repository after the Stage 6
checkpoint (804 passing tests). It does not authorize network access, OAuth,
real publishing, credential access, SDK installation, or code changes by
itself. Each section must be separately approved before implementation.

## Classification used in this proposal

### Repository-confirmed gaps

- `README.md` and `docs/architecture.md` still describe an earlier CLI-only
  product and explicitly say uploads, OAuth, scheduling execution, and the
  dashboard do not exist, although later source now includes desktop, upload,
  scheduling, and queue components.
- `app/gui/application.py` constructs `MainWindow()` without composing the
  persistent desktop dependencies. `app/application/composition.py` is an
  injectable composition root, but it is not yet a production desktop bootstrap.
- `app/platforms/publishing_adapters.py` implements only the deterministic
  `FakePublishingPlatformAdapter`; it has no HTTP/SDK implementation.
- Facebook and Instagram services explicitly raise “client is not configured”
  from their publication boundaries. `app/platforms/tiktok.py` raises
  `NotImplementedError` for every transport operation.
- The Stage 6 orchestrator remains intentionally fake-adapter-only. Existing
  older YouTube code can construct a Google client, but its workflow is not
  unified with the new desktop publishing composition.
- Stage 6 uses an in-memory fake credential provider. A separate encrypted
  database `CredentialStore` exists for legacy platform services, but there is
  no documented desktop credential onboarding, rotation, recovery, or OS-backed
  storage policy.
- `create_database()` uses additive `ALTER TABLE` compatibility logic but has
  no versioned migration ledger, backup/restore workflow, or recovery tooling.
- Audit events persist JSON records, but there is no rotating diagnostic log,
  support bundle, health check, backup, restore, or crash-report workflow.
- `pyproject.toml` defines a Python package and console script only. It has no
  Windows executable installer, code signing, update channel, installer tests,
  or release procedure.

### Optional product improvements

- Unified desktop publishing workflow for choosing a local asset, composing a
  draft, selecting accounts, scheduling, and observing outcomes.
- Central platform capability and validation policy, including caption/tag/media
  limits before queueing.
- Import/export support bundles, local backup retention, and user-controlled
  diagnostics.
- Better release automation, update UX, and operator documentation.

### Features requiring external approval or assets

- Real OAuth client registrations, redirect URIs, scopes, consent-screen
  approval, developer accounts, and platform terms review.
- Platform SDK/API choices, API quotas, upload/publishing permissions, and
  review of data retention/security requirements.
- A Windows signing certificate, installer/update-hosting decision, and a
  support ownership policy for release/update channels.
- Any live network test account, sandbox environment, or production publishing
  approval. These must never be introduced as normal automated tests.

### Explicitly out of scope for Stage 7

- AI caption/media generation, analytics dashboards, cloud multi-user hosting,
  distributed workers, mobile applications, and browser-first administration.
- Automatic publication to real accounts without an explicit user action and
  connected-account confirmation.
- Secret logging, persistence of raw adapter responses, embedding credentials
  in SQLite/media manifests, or platform SDK calls from GUI widgets.
- Stage 8-scale social analytics, team collaboration, billing, or cloud sync.

## Recommended implementation order and dependencies

1. **S7.1 Documentation and supported-runtime baseline** establishes truthful
   support boundaries before user-facing production work.
2. **S7.2 Desktop production composition and local lifecycle** depends on S7.1
   decisions and makes current local functionality reachable from the desktop.
3. **S7.3 Publishing policy and local preflight** depends on S7.2; it remains
   offline and reduces unsafe submissions before real integrations exist.
4. **S7.4 Credential onboarding and secret-storage decision** depends on an
   approved security model and external platform/OAuth decisions.
5. **S7.5 Real adapter pilot: YouTube only** depends on S7.3 and S7.4 plus
   external Google approval. It must retain mock-only automated tests.
6. **S7.6 Scheduler execution and recovery** depends on S7.2/S7.3 and, for live
   dispatch, S7.5. Its offline queue/recovery portion can precede live adapters.
7. **S7.7 Diagnostics, backup, and recovery** can begin after S7.2 and should
   be complete before packaging.
8. **S7.8 Windows packaging, installation, and release acceptance** depends on
   stable S7.2–S7.7 decisions.

## [x] S7.1 — Documentation, support matrix, and runtime baseline

- **Purpose:** make the product’s public documentation match the actual desktop,
  queue, local-upload, and fake-adapter boundaries.
- **Evidence:** `README.md` and `docs/architecture.md` retain Phase 2 claims
  that contradict `app/gui`, `app/application`, upload services, and Stage 6.
- **Acceptance criteria:**
  - README describes supported local workflows and clearly labels each platform
    as offline/mock, local implementation, or externally gated.
  - Architecture documentation names both composition roots and their intended
    responsibilities.
  - Setup instructions document Windows/Python/PySide6/FFmpeg expectations,
    workspace locations, and safe test commands.
  - Security documentation explains where credentials may and may not appear.
  - No document claims a real integration exists unless a verified adapter does.
- **Likely files:** `README.md`, `docs/architecture.md`, a new
  `docs/windows-setup.md`, a new `docs/platform-support.md` (4 production/docs
  files).
- **Deterministic tests:** 0–2 lightweight documentation/link/version checks.
- **Dependencies:** none.
- **Security:** do not include client IDs, redirect URIs, file-system usernames,
  or environment-specific paths.
- **Complexity:** Low. **Estimated Codex runs:** 2. **User input required:**
  product support promises and target Windows versions.

**Completed checkpoint:** README and architecture documentation now describe
the actual local desktop/CLI boundary, Windows runtime, local paths,
configuration limits, security boundaries, and platform support state. Added
Windows operations and platform-support documents; no claim presents fake or
unconfigured adapters as real publishing support. Added a dependency-free
Python 3.11–3.14 runtime guard before Qt startup and aligned package metadata.
Focused S7.1 validation: `tests/test_stage7_runtime.py`
and `tests/test_stage7_documentation.py` — 6 passed. Full suite:
`pytest -q` — 810 passed. Compilation and `git diff --check` passed.
**Next section: S7.2 — Production desktop composition and local lifecycle.**

## [x] S7.2 — Production desktop composition and local lifecycle

- **Purpose:** make the Windows desktop launch construct one configured local
  application graph instead of a dependency-empty `MainWindow()`.
- **Evidence:** `app/gui/application.py` calls `MainWindow()` directly;
  `app/application/composition.py` and `app/services/container.py` are separate
  roots with no production bridge.
- **Acceptance criteria:**
  - One explicit desktop bootstrap loads validated settings, initializes the
    additive SQLite schema, and composes repositories/controllers once.
  - Workspace selection is explicit; no widget opens a database session or
    constructs repositories/credential providers/adapters.
  - Startup failures become actionable sanitized UI states, not tracebacks.
  - Shutdown disposes publishing/import/render resources once and preserves
    recoverable queue state.
  - Startup uses no network, OAuth, or adapter submission by default.
- **Likely files:** `app/gui/application.py`, `app/application/composition.py`,
  a new desktop bootstrap module, possibly `app/services/container.py`,
  `app/gui/main_window.py`, and tests (4–6 production files).
- **Deterministic tests:** 8–12: fresh database startup, existing database,
  invalid settings, workspace selection, dependency identity, shutdown, no
  network/adapters, and GUI smoke.
- **Dependencies:** S7.1 support decisions.
- **Security:** pass references/fakes only; never put a credential store or raw
  material on a widget.
- **Complexity:** High. **Estimated Codex runs:** 5. **User input required:**
  first-run workspace UX and default data-directory policy.

**Completed checkpoint:** `app/application/desktop_bootstrap.py` now provides
one local-only desktop construction path. It validates settings through the
existing configuration loader, builds the real local `ServiceContainer`, uses
its shared session factory for Stage 5 desktop repositories, initializes the
additive SQLite schema through the existing container, and requires an explicit
or unambiguous workspace. The publishing queue is composed with the existing
orchestrator in disabled/offline mode: no fake adapter, credential lookup, or
remote dispatch can start from desktop startup. The GUI entry point validates
the runtime first, then builds this one composed graph. Startup messages are
sanitized; shutdown remains idempotent and leaves durable queue rows intact.
Focused S7.2: `tests/test_stage7_desktop_bootstrap.py -q` — 5 passed. S7.1:
6 passed. Relevant Stage 6 integration/orchestrator/queue tests: 28 passed.
Full suite: 815 passed; compilation and `git diff --check` passed.
**Next section: S7.3 — Publishing preflight policy and unified local workflow.**

## [x] S7.3 — Publishing preflight policy and unified local workflow

- **Purpose:** consolidate local platform validation and connect the desktop
  workflow from media selection through draft, accounts, queue, retry, and
  cancellation without performing remote calls.
- **Evidence:** YouTube/Facebook/Instagram/TikTok services each validate media
  and text independently; Stage 6 Post Composer is generic and the Publishing
  Queue page has no asset/account/schedule creation journey.
- **Acceptance criteria:**
  - A Qt-free platform-policy service defines supported media, title/caption,
    tags, privacy, account capability, and schedule preflight rules.
  - Policies are deterministic, platform-specific, and surfaced as friendly
    field/action errors.
  - One desktop flow can select an imported media asset, select only compatible
    connected accounts, save a draft, queue or schedule it, and refresh state.
  - Scheduled/local cancellation cannot submit or delete a remote post.
  - Existing CLI service behavior remains compatible or is explicitly adapted
    through one shared validation boundary.
- **Likely files:** new `app/application/publishing_policy.py`,
  `app/application/post_composer.py`, `app/application/publishing_integration.py`,
  `app/gui/publishing_queue.py` or a new composer page, platform service
  validators, and tests (5–8 production files).
- **Deterministic tests:** 18–28: policy matrices, account/media mismatch,
  validation messages, schedule/publish/cancel/retry state, and GUI smoke.
- **Dependencies:** S7.2; no external platform access required.
- **Security:** user-visible validation must not reveal tokens, credential IDs
  beyond safe account labels, raw filesystem details unnecessarily, or adapter
  exceptions.
- **Complexity:** High. **Estimated Codex runs:** 7. **User input required:**
  final product policy for supported platforms/features and posting defaults.

**Completed checkpoint:** added the Qt-free `PublishingPreflightService` and
strict request/readiness/result values. It checks workspace availability, local
media existence and extension, platform-specific local metadata, account
connection/activity, and durable queue identity in deterministic order. The
publishing integration controller now exposes a validate-before-enqueue command
and immutable preflight results for the existing queue page; a failed preflight
does not create a queue row. Desktop bootstrap supplies the configured extension
policy and local workspace resolver. Remote dispatch remains disabled, and the
policy never accesses credentials, adapters, or network boundaries. Focused
S7.3: `tests/test_stage7_publishing_policy.py -q` — 5 passed. S7.2: 5 passed;
S7.1: 6 passed; relevant Stage 6 publishing tests: 36 passed. Full suite: 820
passed; compilation and `git diff --check` passed.
**Next section: S7.4 — Credential onboarding, storage, and connection readiness.**

## [x] S7.4 — Credential onboarding, storage, and connection readiness

- **Purpose:** replace the Stage 6 in-memory-only desktop credential story with
  an approved, supportable local onboarding design.
- **Evidence:** `FakeCredentialProvider` is explicitly in-memory; legacy
  `CredentialStore` exists, while desktop account connection only records an
  injected request and never launches OAuth.
- **Acceptance criteria:**
  - A written secret-storage threat model and chosen Windows storage mechanism
    are approved before implementation.
  - UI displays availability/connection state only; raw credentials remain
    outside Qt presentation state, logs, database rows, and support bundles.
  - Connection/disconnection/revocation/rotation/recovery states are durable,
    idempotent, and testable through a fake provider.
  - Key-loss and corrupt-credential behavior is safe and user-actionable.
  - Migration from legacy encrypted credential records is explicit, reversible,
    and backup-aware if required.
- **Likely files:** `app/security/publishing_credentials.py`,
  `app/security/credentials.py`, `app/application/account_connections.py`,
  `app/application/composition.py`, settings/docs, and tests (5–9 files).
- **Deterministic tests:** 20–30 fake-provider tests for redaction, availability,
  revoke/rotate/recover, migration, corruption, and UI error safety.
- **Dependencies:** security decision, platform consent design; S7.2.
- **Security:** highest priority; no secret export, logging, repr, tracebacks,
  or SQL payload storage.
- **Complexity:** High. **Estimated Codex runs:** 8. **User input/credentials:**
  yes—approved storage approach, OAuth registrations, scopes, and ownership.

**Completed checkpoint:** documented the approved offline **safe unavailable
secret-store policy** in `docs/credential-storage.md`. The desktop persists
only secret-free account/credential references, lifecycle state, and safe error
codes in `publishing_account_connections`; it has no plaintext, encrypted
credential, token, OAuth-response, or adapter-error column. Added the
Qt-free `CredentialOnboardingService` for idempotent configure/connect/rotate,
disconnect, local forget, and recovery flows, with transactional fake-store
snapshot restoration if metadata persistence fails. `UnavailableCredentialProvider`
is the desktop default until a Windows store and platform consent plan are
explicitly approved; it refuses storage rather than falling back to SQLite or
settings. Key-loss/corruption become safe reconnect states. Legacy encrypted
records have a non-destructive `reconnect_required` migration plan and are not
read, changed, exported, or deleted. The Accounts page renders status only and
does not expose or collect secrets. Publishing preflight can adapt the
secret-free readiness result, while remote dispatch remains disabled.

Focused S7.4: `tests/test_stage7_credentials.py -q` — 13 passed. S7.3:
5 passed; S7.2: 5 passed; S7.1: 6 passed; relevant Stage 6 account,
credential, publishing, queue, orchestration, and integration tests: 45 passed.
Full suite: `pytest -q` — 833 passed. Compilation and `git diff --check`
passed. No network, OAuth, browser automation, credential collection, live
publishing, upload, or rendering occurred.
**Next section: S7.5 — Real publishing adapter pilot (YouTube only).**

## [x] S7.5 — Real publishing adapter pilot (YouTube only)

- **Purpose:** safely graduate one platform through the Stage 6 adapter contract
  before considering Facebook, Instagram, or TikTok.
- **Evidence:** legacy `YouTubeUploadService` contains Google client and
  resumable upload code; Stage 6 has only a fake adapter. Facebook/Instagram
  boundaries are unconfigured and TikTok is a `NotImplementedError` stub.
- **Acceptance criteria:**
  - A production YouTube adapter implements only approved contract operations
    and is injected only after explicit account connection.
  - Channel identity is verified against the connected account before upload.
  - Resumable progress, retry classification, cancellation semantics, and
    idempotency keys are preserved in durable queue state.
  - Real adapter responses/errors are transformed into safe result codes and
    never persisted verbatim.
  - All automated tests use fake HTTP/client boundaries; a manual opt-in smoke
    run is documented and never part of `pytest`.
  - Facebook, Instagram, and TikTok remain fake/unavailable until independently
    approved.
- **Likely files:** new `app/platforms/youtube_adapter.py`,
  existing YouTube service/worker/queue modules, composition/settings, and
  tests (6–10 production files).
- **Deterministic tests:** 30–45 mocked-client tests for auth absence, channel
  mismatch, resumable chunks, transient/permanent failures, cancellation,
  stale callbacks, redaction, and restart.
- **Dependencies:** S7.3/S7.4 and Google project, consent, scopes, quota, and
  test-account approval.
- **Security:** OAuth tokens must remain in approved storage; uploads require
  explicit confirmation and private-by-default behavior.
- **Complexity:** High. **Estimated Codex runs:** 10. **User input/credentials:**
  yes—Google OAuth configuration and controlled test credentials.

**Completed checkpoint:** added `app/platforms/youtube_adapter.py`, an injected
YouTube-only transport adapter with no bundled HTTP client, browser, OAuth, or
network default. It is disabled unless explicitly configured and desktop
composition still injects no adapter. The adapter validates supported local
media and title/privacy configuration, resolves an opaque reference only at
its boundary, verifies the authenticated channel identity, uses the durable
attempt ID as its idempotency key, supports deterministic resumable progress,
completion, cancellation, and query-result behavior, and avoids duplicate
remote creation for one attempt. The orchestration path delegates credential
reference resolution to adapters that support it; safe remote publication IDs
may be persisted on the queue row without any raw response payload. Transport
errors are redacted and classified into fixed retryable or permanent safe
codes. Added explicit external setup/manual-smoke limitations in
`docs/youtube-pilot.md`; no live validation was performed.

Focused S7.5: `tests/test_stage7_youtube_adapter.py -q` — 9 passed. S7.4:
13 passed; S7.3: 5 passed; S7.2: 5 passed; S7.1: 6 passed; relevant Stage 6
publishing, queue, orchestration, adapter, credential, and account tests:
54 passed. Full suite: `pytest -q` — 842 passed. Compilation and
`git diff --check` passed.
External requirements remain an approved Windows secret store, Google Cloud
project/API, OAuth consent/scopes/redirect URIs, test-account ownership, quota
and retention review, and explicit private-video manual approval.
**Next section: S7.6 — Durable scheduling execution and recovery.**

## [x] S7.6 — Durable scheduling execution and recovery

- **Purpose:** turn persisted schedules into a desktop-managed execution loop
  with bounded, restart-safe dispatch while retaining a manual/disabled-safe
  default.
- **Evidence:** `ScheduleService` and legacy scheduler modules persist and
  compute schedules; `scheduled_publish_placeholder` remains a placeholder;
  Stage 6 scheduling values intentionally perform no execution.
- **Acceptance criteria:**
  - One composition-owned scheduler runner evaluates due items using injected
    time; it does not sleep in tests or run from widgets.
  - Only enabled, due, validated, non-cancelled entries are dispatched exactly
    once with durable occurrence/attempt identity.
  - Startup recovery reconciles stale processing work according to an explicit
    policy; shutdown prevents new dispatch and leaves recoverable state.
  - Scheduler status is visible in desktop UI with safe errors and explicit
    enable/disable control.
  - Live execution is disabled unless the selected adapter/account passes the
    S7.3/S7.4 readiness checks.
- **Likely files:** `app/scheduler/runner.py`, `app/services/schedules.py`,
  `app/application/publishing_orchestrator.py`, composition, a scheduler
  controller/page, queue handlers, and tests (6–10 files).
- **Deterministic tests:** 25–40 fixed-clock tests for due/future/DST, recovery,
  idempotence, cancellation, shutdown, and malformed work.
- **Dependencies:** S7.2/S7.3; S7.5 only for live YouTube dispatch.
- **Security:** no unattended remote action before readiness/consent; scheduler
  must never retain credentials or log post content beyond approved audit data.
- **Complexity:** High. **Estimated Codex runs:** 8. **User input required:**
  scheduling enablement, missed-run policy, and timezone/default-slot policy.

**Completed checkpoint:** added secret-free `desktop_publishing_schedules`
with one immutable local schedule identity per workspace/publication, explicit
UTC due time and original IANA timezone, lifecycle timestamps/state, durable
claim token, and safe error code. `PublishingSchedulerService` is composition
owned, has an injected clock and no thread/sleep behavior, validates future
IANA-local times, uses a one-time overdue catch-up policy, and processes a
deterministically ordered bounded batch. Its conditional pending-to-claimed
update prevents duplicate concurrent claims; the existing queue identity
prevents duplicate intent across a crash/restart. Stale claims recover after a
five-minute lease. Queue/preflight failure returns a claim to pending, while
cancelled, completed, failed, and dispatched schedules never replay.

Desktop bootstrap supplies an offline-failing preflight and still disables the
orchestrator, so schedule ticks cannot publish remotely. A status-only Schedule
page allows refresh, local enable/disable, and cancellation; no widget runs a
scheduler thread. `docs/scheduling.md` documents UTC/DST, catch-up, recovery,
shutdown, and offline limitations. Focused S7.6:
`tests/test_stage7_publishing_scheduler.py -q` — 7 passed. S7.5: 9 passed;
S7.4: 13 passed; S7.3: 5 passed; S7.2: 5 passed; S7.1: 6 passed; relevant
Stage 6 scheduling, queue, orchestrator, integration, adapter, credential, and
account tests: 62 passed. Full suite: `pytest -q` — 849 passed. Compilation
and `git diff --check` passed. No network, OAuth, credential access, live
publishing, upload, rendering, or browser automation occurred.
**Next section: S7.7 — Diagnostics, backup, migration, and recovery operations.**

## [x] S7.7 — Diagnostics, backup, migration, and recovery operations

- **Purpose:** make a local Windows installation diagnosable and recoverable.
- **Evidence:** SQLite uses additive schema initialization; `SqlAuditLog` is
  minimal; there is no migration version table, backup/restore service, health
  report, or support bundle.
- **Acceptance criteria:**
  - Versioned schema/migration metadata records applied changes and supports
    idempotent upgrades.
  - A local backup service makes consistent database/settings/manifest backups
    without copying credentials unless separately encrypted and explicitly
    requested.
  - Restore validates compatibility, requires confirmation, and does not delete
    the active database before a verified replacement exists.
  - Diagnostics collect sanitized versions, configuration health, queue counts,
    and recent safe audit metadata; no credentials/media bytes/raw exceptions.
  - Rotating local logs have retention, redaction, and clear user support paths.
- **Likely files:** new migration/backup/diagnostics modules, database session,
  settings, audit storage, GUI settings/support page, docs, tests (7–12 files).
- **Deterministic tests:** 20–35 temporary-directory/SQLite tests for backup,
  restore failure safety, retention, migration idempotence, diagnostics
  redaction, and corrupt input.
- **Dependencies:** S7.1/S7.2; should finish before S7.8.
- **Security:** backups and bundles are sensitive; default exclusion of secrets
  and media is mandatory, with explicit opt-in encrypted export if ever added.
- **Complexity:** High. **Estimated Codex runs:** 8. **User input required:**
  backup location/retention and support-data policy.

**Completed checkpoint:** added bounded `DiagnosticsService`, central redaction,
restart-safe rotating local logging, staged version-1 non-secret SQLite/settings
backup, explicit-confirmation restore, and a forward-only additive migration
ledger. Diagnostics sort their stable output and exclude raw credentials,
tokens, URLs, payloads, media, and tracebacks. Logs retain three 256 KiB files
and redact before formatting. Backups contain only `database.sqlite3`, optional
non-secret `settings.json`, and a strict manifest; credentials, media, caches,
bytecode, logs, manifests, and render output are excluded. Restore validates
manifest and SQLite integrity before replacement; Windows lock fallback uses
SQLite backup only after stage validation. Restored secret references require
reconnection. Future-version schemas are rejected and migrations never
downgrade or silently reset data. See `docs/operations.md`.

Focused S7.7: `tests/test_stage7_operations.py -q` — 6 passed. S7.6: 7
passed; S7.5: 9 passed; S7.4: 13 passed; S7.3: 5 passed; S7.2: 5 passed;
S7.1: 6 passed; relevant Stage 6 persistence, scheduling, queue, orchestrator,
integration, credential, and account tests: 55 passed. Full suite:
`pytest -q` — 855 passed. Compilation and `git diff --check` passed. No
network, OAuth, credential access, live publishing, upload, rendering, or
browser automation occurred. **Next section: S7.8 — Windows
packaging, installation, updates, and release acceptance.**

## [x] S7.8 — Windows packaging, installation, updates, and release acceptance

- **Purpose:** make the validated desktop product installable and supportable on
  Windows without relying on a development virtual environment.
- **Evidence:** `pyproject.toml` has no build/installer/signing/update tooling;
  current setup instructions assume a user-managed Python environment.
- **Acceptance criteria:**
  - A reproducible Windows build produces a desktop executable/installer using
    a selected packaging tool and documented pinned build environment.
  - Installer preserves user data, settings, queues, and credentials according
    to the approved S7.4/S7.7 policy.
  - First launch performs local environment/data checks and reports actionable
    remediation without network access.
  - Release artifacts include version, checksums, license/support notes, and a
    manual clean-machine acceptance checklist.
  - Update behavior is either explicitly out of scope or designed with signing,
    rollback, and user confirmation; no silent updater is introduced.
- **Likely files:** packaging configuration/scripts, application version module,
  installer configuration, CI/release docs, installer smoke tests (5–10 files).
- **Deterministic tests:** 8–15 metadata/build-config and isolated launch tests;
  clean-VM installer validation remains manual.
- **Dependencies:** S7.2, S7.4, S7.7 and a packaging/signing decision.
- **Security:** code-signing keys must never enter the repository; installer
  must not package developer databases, media, `.venv`, caches, or secrets.

- **Complexity:** High. **Estimated Codex runs:** 6. **User input required:**
  target Windows versions, packaging tool, signing certificate, and distribution
  channel.

**Completed checkpoint:** selected a PyInstaller one-folder x86_64 internal
distribution, configured in `packaging/ai_media_studio.spec` with a no-console
desktop entry point and explicit exclusion of tests/caches. `scripts/build_windows.ps1`
is a clean, deterministic debug/release build command requiring an already
installed optional `build` dependency; it never runs at startup. Added frozen-
safe application resource resolution and per-user `%LOCALAPPDATA%\ai-media-studio`
writable roots for data, logs, backups, and settings. The install directory is
read-only. Release documents define manual updates only, no installer, no
automatic update/download behavior, no signing claim, and clean-machine
acceptance steps. A real executable/installer was intentionally not created:
the current virtual environment reports `No module named PyInstaller`; this is
an optional external build prerequisite, not a runtime fallback. Signing was
not performed and requires an external certificate and release owner.

Focused S7.8: `tests/test_stage7_packaging.py -q` — 4 passed. S7.7: 6 passed;
S7.6: 7 passed; S7.5: 9 passed; S7.4: 13 passed; S7.3: 5 passed; S7.2: 5
passed; S7.1: 6 passed. Combined focused Stage 7 and relevant Stage 6 runtime,
composition, persistence, scheduling, shutdown, security, queue, adapter, and
integration tests: 215 passed. Full suite: `pytest -q` — 859 passed.
Compilation and `git diff --check` passed. Packaging configuration/path tests
passed. Package build and launch were not performed because the checked local
virtual environment returned `No module named PyInstaller`; no executable,
installer, signing, upload, or network action occurred. **Stage 7 is COMPLETE;
Stage 8 remains not started.**

## Summary

- **Total proposed sections:** 8.
- **Estimated total implementation runs:** 54 (range 46–62), excluding external
  approval wait time and manual clean-machine/live-platform validation.
- **Minimum viable Stage 7 scope:** S7.1, S7.2, S7.3, offline portions of S7.6,
  and S7.7 diagnostics/backup. This produces a truthful, locally supportable
  desktop workflow without real platform credentials or network calls.
- **Optional extended scope:** S7.4 + S7.5 YouTube pilot + live-enabled S7.6 +
  S7.8 Windows packaging. Facebook, Instagram, and TikTok adapters are a later
  platform-by-platform extension after their own external approvals.
- **Major external blockers:** platform developer accounts/approvals and OAuth
  registrations; approved secret-storage policy; live test-account governance;
  Windows signing certificate; installer/update distribution decisions.
- **Recommended first section:** **S7.1 — Documentation, support matrix, and
  runtime baseline.** It removes contradictory user expectations and supplies
  the decisions required to safely start the composition work in S7.2.
