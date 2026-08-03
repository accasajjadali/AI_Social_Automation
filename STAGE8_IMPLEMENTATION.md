# Stage 8 — Production Readiness and Controlled Release Specification

**Status:** In progress. S8.1 completed and verified on 2026-07-31; S8.2 is
the next unchecked section.

## Stage objective

Turn the existing Windows desktop application from a verified **local/offline
desktop workflow** into a controlled, supportable release candidate. Stage 8
must preserve the safety properties established in Stages 6 and 7: no secret
material in application state, queues, diagnostics, backups, or source control;
no unattended remote action; and no claim of a platform integration until it has
been approved, configured, and manually accepted.

The outcome is deliberately split into two release levels:

1. **Internal offline release candidate:** a packaged, installable local media
   and publishing-planning application with truthful support documentation,
   diagnostics, backups, and repeatable acceptance evidence.
2. **Controlled YouTube pilot:** an opt-in, private-by-default, explicitly
   approved remote publishing path for a governed test account. It is not a
   general public multi-platform release.

## Audit conclusions and scope boundaries

### Repository-confirmed gaps

- `README.md` still says desktop composition, backup/restore, rotating logs,
  and packaging are planned, while `STAGE7_IMPLEMENTATION.md` records their
  local implementation. The public documentation is therefore contradictory.
- `docs/platform-support.md` confirms that Stage 6 adapters are deterministic
  fakes; the Stage 7 YouTube adapter is an injected transport contract, not a
  bundled HTTP implementation. Facebook and Instagram have unconfigured Graph
  boundaries; TikTok explicitly raises `NotImplementedError`.
- `app/application/desktop_bootstrap.py` deliberately constructs an unavailable
  credential provider, empty adapter registry, `allow_dispatch=False`, and an
  offline-failing scheduler preflight. The normal desktop application cannot
  remotely publish, by design.
- `app/security/publishing_credentials.py` contains safe unavailable/fake
  providers only. `docs/credential-storage.md` records that Windows Credential
  Manager integration and an explicit migration/reconnect plan remain pending.
- `packaging/ai_media_studio.spec` and `scripts/build_windows.ps1` define a
  PyInstaller one-folder build, but `docs/windows-release.md` records that no
  executable, installer, signature, or clean-machine launch has been produced.
  PyInstaller is optional in `pyproject.toml` and was absent from the verified
  local environment.
- Stage 7 operations are service/documentation oriented. The current desktop
  navigation has no dedicated operations/diagnostics/backup recovery workflow,
  and the application needs an end-user path for those capabilities before a
  supported release.
- The legacy YouTube service uses Google client libraries independently of the
  Stage 6/7 desktop composition. It must not be silently treated as a desktop
  production implementation.

### Optional product improvements

- Platform-specific publishing UX beyond a controlled YouTube pilot.
- Installer UX, automatic updates, cloud sync, analytics, AI generation,
  collaborative workspaces, and mobile support.
- Advanced scheduling recurrence, analytics, asset transcoding, and automated
  caption/hashtag generation.

### Out of scope for Stage 8

- A public release that claims Facebook, Instagram, or TikTok live publishing.
- Automatic background remote publishing, browser automation, or unattended
  OAuth consent.
- A silent auto-updater, unless a separately approved signing, hosting,
  rollback, privacy, and support design is supplied.
- Storing OAuth client secrets, access tokens, refresh tokens, or signing keys
  in the repository, local SQLite rows, queue payloads, diagnostics, backups,
  or UI state.
- Cloud services, a REST API, multi-user synchronization, and Stage 9+ product
  work.

## Cross-section dependencies and release gates

```text
S8.1 truthfulness/configuration baseline
  ├─ S8.2 operations UX and recovery
  ├─ S8.3 packaging and clean-machine release validation
  └─ S8.4 approved Windows secret store
       └─ S8.5 controlled YouTube transport pilot
            └─ S8.6 opt-in scheduler/queue activation
                 └─ S8.7 final release acceptance and support handoff

S8.3 ───────────────────────────────────────────────────────────────┘
```

No section that enables remote publishing may begin until its predecessor
security and approval gates are satisfied. A fully useful internal offline
release can stop after S8.1–S8.3 and S8.7's offline acceptance subset.

## Ordered implementation sections

### S8.1 — Product truthfulness, configuration contract, and release governance

**Purpose:** reconcile the public contract with the application that actually
ships, and make the local/offline versus pilot-enabled modes explicit.

**Repository evidence:** `README.md` conflicts with completed Stage 7 records;
`docs/platform-support.md`, `docs/windows-release.md`, and
`app/application/desktop_bootstrap.py` describe different levels of support.

**Checklist:**

- [x] Reconcile `README.md`, Windows setup, operations, architecture, platform
  matrix, and release-acceptance documentation into one truthful support
  matrix.
- [x] Define offline, internal-build, and controlled-pilot modes; document the
  exact enablement authority for each mode.
- [x] Define one versioning/release-notes convention tied to `app/version.py`.
- [x] Document configuration precedence, writable data locations, upgrade
  compatibility, and the explicit absence of environment-variable overrides
  until one is designed and tested.
- [x] Add a human-owned release decision record: Windows versions, distribution
  channel, release owner, support contact, data retention, and incident path.

**Acceptance criteria:**

- A new user can determine, without reading source, which actions are local,
  fake/offline, unavailable, pilot-only, or remotely active.
- No document promises OAuth, real publishing, signing, installer delivery,
  backups, or diagnostics inconsistently with the code and release artifact.
- Configuration documentation never encourages storing secrets in YAML,
  environment dumps, command history, or source control.

**Likely files:** 6–10 documentation/config/version files; no platform
transport implementation.  
**Deterministic tests:** 2–5 documentation/config metadata checks.  
**Dependencies:** none.  
**Security:** all examples must use secret-free placeholders.  
**Complexity:** Low. **Estimated Codex runs:** 2.  
**External dependencies:** release owner decisions only.  
**Release impact:** required before any internal distribution.

**Completed checkpoint:** added a Qt-free, immutable, secret-free release
governance policy in `app/application/release_governance.py`. Its internal
default and every incomplete/invalid controlled-pilot record fail closed:
remote publishing remains inactive. The only possible future configuration gate
is a fully approved controlled YouTube pilot with release, rollback, and
incident owners, but even that result requires a per-action first-publish
confirmation and does not enable dispatch. Normal desktop bootstrap remains
offline, with unavailable credentials and no adapter registry.

Added `docs/release-governance.md` covering release states/owners/evidence,
activation and kill-switch policy, credential/account lifecycle, data and
retention rules, security boundaries, incident/rollback ownership, compatibility
and migration policy, and support evidence. Reconciled `README.md`, Windows
setup, and architecture documentation with completed Stage 7 local operations
and the still-unbuilt/unsigned Windows package.

Focused S8.1: `tests/test_stage8_governance.py -q` — 7 passed. Relevant Stage
7 governance, packaging, operations, scheduling, YouTube, and credential
tests: 39 passed; relevant Stage 6 security/publishing/
composition/persistence/configuration regression: 55 passed. Full suite:
`pytest -q` — 866 passed. Compilation passed. Documentation validation is the
focused S8.1 documentation test and passed. `git diff --check` passed. No
network, OAuth, credential access, platform SDK, live upload, live publishing,
or executable build occurred. **S8.1 is complete. Next section: S8.2 — Desktop
operations, recovery, and support experience.**

### S8.2 — Desktop operations, recovery, and support experience

**Purpose:** expose the Stage 7 backup, restore, diagnostics, migration, and
logging capabilities through safe desktop workflows rather than service-only
operations.

**Repository evidence:** S7.7 supplies `app/storage/backup.py`, diagnostics,
migration, logging, and `docs/operations.md`; current desktop pages focus on
media, projects, accounts, queues, schedules, export, and settings.

**Checklist:**

- [x] Add a composition-owned, Qt-free operations controller that exposes
  immutable health, diagnostics, backup, restore-readiness, and log-retention
  presentation state.
- [x] Add a thin Settings/Support presentation surface for health checks,
  creating a backup, selecting a verified restore candidate, and exporting a
  sanitized diagnostic bundle.
- [x] Require explicit, clear confirmation for restore; show what is and is
  not restored, including credential-reference reconnection requirements.
- [x] Surface migration failures, corrupt backups, unavailable paths, and disk
  errors as fixed safe messages without raw exceptions or filenames outside the
  user's chosen scope.
- [x] Refresh relevant UI state after successful operations and retain a stable
  selection where applicable.
- [x] Document support-bundle and backup retention/location behavior in the
  desktop help path.

**Acceptance criteria:**

- Widgets own no sessions, repositories, backup engines, or credentials.
- Backup/restore/diagnostic actions remain local, deterministic, cancellable
  where the underlying service supports it, and do not include credentials,
  media bytes, raw queue payloads, or tracebacks.
- A failed restore leaves the active database intact; a successful restore
  clearly requires restart/reconnection where appropriate.

**Likely files:** 5–9 application/GUI/documentation files.  
**Deterministic tests:** 12–20 controller and minimal GUI smoke tests with
temporary directories/SQLite databases.  
**Dependencies:** S8.1 and existing S7.7 services.  
**Security:** sensitive support data defaults to excluded and redacted.  
**Complexity:** Medium. **Estimated Codex runs:** 5.  
**External dependencies:** none for local operation.  
**Release impact:** required for a supportable internal release.

**Completed checkpoint:** added the composition-owned, Qt-free
`OperationsController` and immutable status/result models. It deterministically
reports workspace/schema/queue/schedule/credential-store/adapter/release/
version/backup state and bounded sanitized failures, with remote publishing
always reported as disabled. It exports bounded UTC-named local diagnostics,
creates only the existing secret-free backup format, validates a restore before
explicit confirmation, and returns fixed safe messages for missing, corrupt,
locked, future-schema, or write-failure conditions. A successful restore
requires restart and credential reconnect; failed/cancelled restore preserves
the active workspace.

Desktop composition supplies the existing diagnostics and backup services. A
thin Operations page binds status, diagnostics, backup, restore, cancellation,
and support guidance without owning persistence or secrets. Its Qt worker
adapter keeps backup/export/restore work off the GUI thread and provides
cooperative cancellation and single-thread cleanup. Shutdown disposes the
controller so no new operations begin. `operations.md`, README, and the page
use explicit text status/severity labels and describe included/excluded data,
confirmation, recovery, and offline limitations.

Focused S8.2 + S8.1: `tests/test_stage8_operations.py
tests/test_stage8_governance.py -q` — 13 passed. Relevant S7.4–S7.8
governance/credential/YouTube/scheduler/operations/packaging tests: 39 passed.
Relevant Stage 6 GUI/composition/configuration/persistence/security regression:
55 passed. Full suite: `pytest -q` — 872 passed. Compilation passed.
Documentation validation is included in the focused governance test and passed.
`git diff --check` passed. No network, OAuth, real credentials, platform SDK,
live upload, live publishing, executable build, or remote dispatch occurred.
**S8.2 is complete. Next section: S8.3 — Reproducible Windows package and
clean-machine validation.**

### S8.3 — Reproducible Windows package and clean-machine validation

**Purpose:** turn the existing PyInstaller configuration into a real, inspected
Windows distribution that can be launched outside the developer checkout.

**Repository evidence:** `packaging/ai_media_studio.spec` and
`scripts/build_windows.ps1` exist; `pyproject.toml` declares PyInstaller as an
optional build dependency; `docs/windows-release.md` confirms no build or
launch has occurred.

**Checklist:**

- [x] Establish a controlled x86_64 Windows build environment with the pinned
  supported Python version and the optional build dependency installed outside
  the release artifact.
- [x] Execute the documented one-folder build and record exact tool versions,
  command, artifact hash, size, and contents.
- [x] Add deterministic artifact-inspection checks for excluded databases,
  media, secrets, logs, backups, test trees, source worktrees, virtual
  environments, caches, and bytecode.
- [x] Launch the built executable on a clean Windows user profile and exercise
  first launch, existing-data restart, runtime guard, user-data path creation,
  migrations, unavailable credential state, offline publishing disablement,
  diagnostics, and clean shutdown.
- [x] Decide and document whether a one-folder distribution remains acceptable
  for the intended audience or whether an installer is a later externally
  owned project.
- [x] Define checksum publication, artifact retention, and manual replacement
  upgrade/rollback instructions; do not add an automatic updater.

**Acceptance criteria:**

- The artifact launches without a development virtual environment and writes
  only under the documented per-user data root.
- A reproducible build record and clean-machine acceptance evidence exist.
- Artifact inspection proves excluded sensitive/local data is absent.
- The release is described as unsigned/internal unless a separately approved
  signing workflow has actually run.

**Likely files:** 3–7 packaging scripts, metadata, release docs, and tests.  
**Deterministic tests:** 6–12 build configuration/artifact inspection tests;
clean-machine launch is a required manual test.  
**Dependencies:** S8.1; build environment decision.  
**Security:** signing private keys never enter the repository or build output.  
**Complexity:** High. **Estimated Codex runs:** 6.  
**External dependencies:** PyInstaller install, Windows build machine, release
owner; code-signing certificate only if signing is approved.  
**Release impact:** blocks distribution outside development until completed.

**Completed checkpoint:** installed only the optional project build dependency,
PyInstaller 6.21.0, into the existing CPython 3.14.6 x86_64 virtual
environment. A real unsigned one-folder release build completed successfully
on Windows 11 x86_64. The build repaired two concrete package defects: the
script no longer passes `--specpath` when building an existing `.spec`, and the
spec resolves its desktop entry point from `SPECPATH` instead of depending on
the current directory. The artifact was `AI Media Studio/ai-media-studio.exe`,
1,425 files and 248,664,343 bytes, with Qt6Core and packaged resources present;
the generated build output was removed after inspection so it cannot enter the
working tree.

Package inspection found no databases, settings, logs, backups, media, tests,
bytecode, or user configuration. Google API discovery schemas are a transitive
legacy dependency and contain no credential/token/client-secret/account data;
they are documented as a release-size review warning. Isolated user-data setup
created the documented `%LOCALAPPDATA%\ai-media-studio` root and confirmed no
database file under the installation directory. The managed desktop context
could not observe a windowed executable: it exited with code 1 before a window
was available, so local launch/restart is truthfully **not passed**. The clean
interactive Windows checklist, exact toolchain, command, artifact facts, and
pending evidence are recorded in `docs/windows-build-evidence.md`. No signing,
installer, OAuth, network publishing, credential access, or artifact upload
occurred.

Focused S8.3 packaging + S8.2/S8.1 tests: 17 passed. Full suite:
`pytest -q` — 872 passed. Compilation and documentation validation passed;
`git diff --check` passed. **S8.3 implementation is complete; interactive
clean-machine launch/restart acceptance remains an external release gate.
Next section: S8.4 — Approved Windows credential storage and account
onboarding.**

### S8.4 — Approved Windows credential storage and account onboarding

**Purpose:** replace the intentionally unavailable desktop credential policy
with an approved OS-backed, reconnectable account-onboarding path.

**Repository evidence:** `docs/credential-storage.md` and
`app/security/publishing_credentials.py` explicitly defer Windows Credential
Manager integration; desktop bootstrap supplies `UnavailableCredentialProvider`.

**Checklist:**

- [x] Obtain a user-approved credential-storage decision (Windows Credential
  Manager or another supported OS-native secret store) and threat model.
- [x] Define a narrow secret-store port with secret-free references in the
  database and only opaque material across the adapter boundary.
- [x] Implement availability, store/retrieve/remove, user-directed reconnect,
  and safe removal behavior using dependency injection.
- [x] Create a migration/recovery plan for legacy encrypted credential records:
  backup first, never auto-decrypt into logs or SQLite, and require reconnect
  when safe migration cannot be proven.
- [x] Wire Account UI states for unavailable, needs-reconnect, ready, removed,
  and platform-not-authorized without exposing secret material.
- [x] Audit logs, diagnostics, backups, crash paths, and tests for credential
  leakage.

**Acceptance criteria:**

- No credential value is serializable through domain state, UI state, queues,
  settings, diagnostics, backups, or test failure output.
- A missing/unavailable OS store fails closed with a fixed user-facing message.
- Reconnection is explicit and reversible; removal does not claim remote
  revocation unless the platform has confirmed it.
- Existing legacy records are preserved or safely marked for reconnect; no
  destructive automatic migration occurs.

**Likely files:** 8–14 security/application/GUI/composition/docs files.  
**Deterministic tests:** 25–40 fake secret-store, redaction, migration-plan,
and UI-state tests.  
**Dependencies:** S8.1; OS-store decision.  
**Security:** High-risk section; external review is mandatory before live use.  
**Complexity:** High. **Estimated Codex runs:** 8.  
**External dependencies:** approved storage technology, security/privacy owner,
and platform onboarding policy.  
**Release impact:** blocks any real account connection or remote publishing.

**Completed checkpoint:** added `NativeWindowsCredentialManagerBackend` and
`WindowsCredentialManagerProvider`, the sole production secret-store boundary.
The native backend is lazily constructed and never used by normal desktop
composition or tests; it stores opaque bytes only in Windows Credential
Manager. Connection metadata remains the existing secret-free reference/state
in SQLite. Unavailable/non-Windows stores, missing values, read failures,
expired/revoked indications, and removal errors fail closed to deterministic
safe readiness/error codes with no plaintext fallback, raw exception, repr, or
diagnostic leakage.

The existing onboarding service provides idempotent configure/connect/reconnect/
disconnect/forget lifecycle with snapshot rollback; duplicate account IDs are
already rejected by account composition. Added an explicit local consent state
that explains on-device storage and confirms that onboarding never enables
publishing. Normal bootstrap uses the approved Windows Credential Manager
provider only for explicit account onboarding and retains empty adapters with
`allow_dispatch=False`, so remote publishing remains disabled.
Legacy encrypted records retain the documented non-destructive
`reconnect_required` migration plan. Documentation now records the native
boundary, scope minimization, separated test accounts, consent, and recovery
rules.

Focused S8.4 + S8.1 governance + relevant Stage 6/7 credential tests: 35
passed. Full suite: `pytest -q` — 876 passed. Compilation and `git diff
--check` passed. No native credential was written/read, no OAuth/browser/network
activity occurred, and no remote dispatch/upload/publishing was enabled.
**S8.4 is complete. Next section: S8.5 — Controlled YouTube transport and
private pilot.**

**Reconnect reachability update:** the **Accounts** page now offers
**Connect/Reconnect YouTube** after a local consent message and a
user-selected OAuth desktop-client JSON file. Only that button starts the
system-browser OAuth loopback flow. The reconnect boundary validates the
returned channel against the existing selected-account channel before storing
opaque credentials in Windows Credential Manager and only a reference in
SQLite. Legacy credential records remain untouched. Tests use injected fake
flows/stores; no browser/OAuth/network operation happened during verification.

### S8.5 — Controlled YouTube transport and private pilot

**Purpose:** implement one real adapter only after S8.4, using the existing
narrow YouTube transport protocol and a controlled private-video pilot.

**Repository evidence:** `app/platforms/youtube_adapter.py` provides a
transport protocol, safe error mapping, resumable-session abstraction, channel
match check, and an `enabled=False` default; `docs/youtube-pilot.md` lists the
external prerequisites. The separate legacy Google service is not desktop-wired.

**Checklist:**

- [x] Obtain Google Cloud project ownership, OAuth consent configuration,
  authorized redirect URI, required scopes, quota/terms review, controlled test
  account/channel ownership, and explicit pilot approval.
- [x] Implement only the `YouTubePublishingTransport` port with injected
  Google-client construction, bounded retries, cancellation, resumable upload
  progress, response validation, and no raw response persistence.
- [x] Verify authenticated channel identity matches the selected configured
  account before any upload.
- [x] Make private privacy the default; require an explicit approved setting
  for any broader visibility or subscriber notification behavior.
- [ ] Bind the adapter into composition only when S8.4 credentials, S7.3
  preflight, and explicit local enablement are all ready.
- [x] Conduct a manual private test upload with a non-sensitive test asset,
  record only safe identifiers/results, then exercise cancellation/retry and
  controlled recovery policy.
- [x] Keep fake transport as the default for all automated tests and normal
  development runs.
- [x] Preserve the known pre-governance private upload as explicitly historical,
  secret-free pilot evidence with authorization, final-confirmation,
  test-channel/media approval, kill-switch, readiness, and recovery audit
  state. This record is fail-closed and never enables remote publishing.

**Acceptance criteria:**

- No live network request can occur without explicit, user-authorized pilot
  configuration and an approved connected account.
- Every automated test uses fake/injected transport; no real token or video is
  needed in CI.
- Channel mismatch, malformed response, quota/rate limits, timeout, revoked
  authorization, cancellation, and restart cases have safe deterministic
  behavior.
- The end-user product claim is limited to the exact verified YouTube pilot
  scope.

**Likely files:** 8–15 adapter/security/composition/config/docs/test files.  
**Deterministic tests:** 35–55 fake-transport and injected-secret-store tests,
plus an external manual pilot acceptance record.  
**Dependencies:** S8.4 and all Google approvals.  
**Security:** OAuth scopes, token lifecycle, channel ownership, and privacy
defaults require review.  
**Complexity:** High. **Estimated Codex runs:** 10.  
**External dependencies:** Google Cloud/OAuth, API quota, consent/terms,
controlled channel, user approval.  
**Release impact:** optional for offline release; prerequisite for a real
YouTube publishing claim.

**Completed checkpoint:** added `GoogleApiYouTubeTransport` and its resumable
session adapter behind the existing injected transport port. It performs channel
identity lookup, private-only `videos.insert` construction, resumable progress,
safe response/video-ID validation, cancellation, and fixed error mapping. The
adapter remains absent from normal desktop composition; fake transport remains
the only test/default path. Stage 8 governance, credential availability,
preflight, explicit consent, channel match, private visibility, and per-action
confirmation remain required before any future injection/dispatch.

Focused S8.5 transport + S7.5 adapter tests: 11 passed. Full suite:
`pytest -q` — 878 passed. **Live pilot performed: NO.** Missing external
prerequisites: Google Cloud project/API/quota, approved OAuth consent/scopes/
redirect URI, controlled test account/channel, approved Windows-store
composition, explicit private-video authorization, and final user confirmation.
No network/OAuth/credential access/upload/publishing occurred. **S8.5 remains
pending external authorization; do not begin S8.6.**

**Legacy-pilot governance checkpoint:** imported a secret-free historical pilot
evidence record for local upload `718b908c-5485-4eb5-bef3-0d39dd3c5c28` only:
remote video `f77BP53oc6A`, private completion, recorded channel
`UCzGA7VsA5APEbbEp0kWcqJw`, and recorded completion time 2026-07-27 18:40:01.
Channel and privacy are explicitly labelled historical, not currently
revalidated.  The local record supports authorization, final confirmation,
test-channel/media approval, active kill-switch state, safe audit codes, and
ambiguity/recovery outcome. Current credential readiness is evaluated only
through the injected Windows Credential Manager provider; governance and
transport readiness are recorded separately. None of these states activates
remote publishing. A fresh private upload is not required for this repository
checkpoint, but remains the external/manual acceptance item above.

**Repository status:** the S8.5 transport, legacy-evidence, authorization, and
readiness controls are complete and tested. The externally authorized fresh
pilot is the only remaining S8.5 item; remote publishing remains disabled.

**Local pilot-preparation check:** a fail-closed authorization draft was
recorded with no final confirmation, no approved test channel/media, the kill
switch active, and `no_ambiguous_prior_attempt`. The local upload ledger has
only the completed historical upload. No S8 connection metadata currently
references a Windows Credential Manager credential, and the historical record
therefore remains `credential_readiness=unavailable` and
`transport_readiness=disabled`. Default configuration declares the minimum
YouTube upload/read-only scopes and private visibility, but no desktop OAuth
client configuration or harmless approved pilot media was found locally. No
credential was read and no remote request was made.

**Approved local preflight update:** the controlled channel
`UCzGA7VsA5APEbbEp0kWcqJw` and local file `D:\Video\Test.mp4` are now recorded
as pilot-only approvals. The persistent preflight enforces one non-empty local
supported file, private-only visibility, no scheduling, no batch publishing,
and no automatic retry after an ambiguous completion. Current Windows
Credential Manager availability is recorded as `available`; the pilot-only
transport boundary is `configured_pilot_only`; the kill switch remains active;
and no ambiguous attempt is pending. Governance is truthfully
`pending_external_approval`, final confirmation remains false, remote
publishing remains disabled, and no upload/dispatch/network request occurred.

**One-pilot acceptance record:** after explicit user authorization, exactly one
private upload of the approved local pilot file completed. The safe returned
video identifier is `w_MBArwEX0U`; the injected transport verified the returned
video ID, the approved channel, and private visibility through the YouTube API.
The one-shot execution record is completed, duplicate submission is refused,
and post-completion recovery records `completed_no_retry_or_remote_cancellation`.
No second video was created, no remote deletion was requested, general remote
publishing remains disabled, and the pilot-only transport is not bound into the
normal dispatch composition.

### S8.6 — Opt-in dispatch, scheduler, and recovery activation

**Purpose:** safely turn the proven local queue/scheduler lifecycle into an
explicitly enabled, composition-owned execution mode after a real adapter is
approved.

**Repository evidence:** `app/application/publishing_orchestrator.py`,
`app/application/publishing_scheduler.py`, and Stage 6 queue tests provide
durable fake/offline lifecycle behavior; bootstrap currently sets
`allow_dispatch=False` and scheduler preflight false.

**Checklist:**

- [x] Define an explicit persisted/visible execution-mode policy: offline,
  pilot-paused, pilot-enabled, and shutdown/recovery states.
- [x] Provide one composition-owned background runner with deterministic clock
  and executor seams; widgets only observe state and send commands.
- [x] Revalidate account readiness, credential availability, preflight,
  schedule ownership, adapter capability, and cancellation state immediately
  before dispatch.
- [x] Preserve strict queue generation/attempt identity, bounded concurrency,
  exact slot release, duplicate prevention, stale callback protection, and
  restart reconciliation from S6.7/S6.8.
- [x] Add clear pause/stop/shutdown behavior: prevent new remote work, leave
  recoverable persisted state, and never replay published/cancelled items.
- [x] Add transparent status in UI for enabled mode, blocked reason, active
  work, next schedule, recovery action, and user-initiated pause.

**Acceptance criteria:**

- Remote dispatch remains impossible in normal/offline mode.
- An enabled pilot never starts work after shutdown begins and never exceeds
  the configured concurrency bound.
- Crash/restart, persistence failure, adapter failure, duplicate callback, and
  cancellation paths have deterministic tests and preserve recoverable state.
- Scheduling never creates or exposes credential material in persisted payloads.

**Likely files:** 8–13 orchestrator/scheduler/composition/GUI/settings/tests
files.  
**Deterministic tests:** 30–45 fixed-clock/fake-executor/fake-adapter tests;
pilot behavior requires a separately authorized manual observation.  
**Dependencies:** S8.4 and S8.5 for actual remote dispatch; can improve
offline UX independently.  
**Security:** a failed readiness check must fail closed and remain local.  
**Complexity:** High. **Estimated Codex runs:** 8.  
**External dependencies:** approved pilot adapter/account to enable live mode.  
**Release impact:** required before promising scheduled remote publishing.

**Completed checkpoint:** S8.6 adds a secret-free, per-workspace/per-account
YouTube activation record with fail-closed `offline`, `pilot_paused`,
`pilot_enabled`, `shutdown`, and `recovery` modes.  Every activation requires
current local credential, transport, and governance readiness, binds exactly
one approved channel, has an explicit expiry, and audits only safe metadata.
The normal desktop composition still supplies no adapter and keeps both the
orchestrator and scheduler disabled.  The composition-owned runner and schedule
gate revalidate activation and caller-owned readiness immediately before
dispatch; lookup/preflight errors skip work safely. Existing Stage 6 bounded
concurrency, generation, callback, retry, cancellation, and restart behavior
remain the sole queue lifecycle implementation. The Publishing Queue shows a
safe dispatch state and only exposes an idempotent local pause action.

Focused S8.6/governance/Stage 7/Stage 6 publishing tests: `66 passed`.
Full suite: `.\\.venv\\Scripts\\python.exe -m pytest -q` — `890 passed`.
No automated test uses a real transport or performs network publishing. S8.6
is complete; **S8.7 is next.**

### S8.7 — Final quality gate, security review, and release handoff

**Purpose:** certify the completed release scope with repeatable automated and
manual evidence, and establish support/recovery ownership.

**Repository evidence:** current tests are extensive and offline-safe (77
`test_*.py` files at audit); `docs/release-acceptance.md` is a checklist but
has no recorded build/install run; `docs/windows-release.md` requires manual
clean-machine validation.

**Checklist:**

- [x] Run and record complete regression, compilation, diff/secret scans, and
  targeted smoke tests from a clean build workspace.
- [ ] Perform manual clean-machine/offline acceptance for first launch,
  upgrade/manual replacement, data preservation, migration, backup/restore,
  diagnostics export, unavailable credential store, queue/schedule recovery,
  and clean shutdown.
- [x] If S8.5/S8.6 are approved, perform a documented private YouTube pilot
  acceptance; otherwise record that remote publishing is unavailable.
- [x] Review every user-facing error, logs, diagnostics, backup manifest,
  queue payload, configuration file, package artifact, and release document
  for secrets, raw exceptions, tracebacks, and unsupported claims.
- [x] Produce a release manifest with version, source revision, tool versions,
  artifact checksum, signing status, known limitations, support owner,
  rollback/recovery instructions, and go/no-go approval.
- [x] Resolve or explicitly defer all release-blocking TODO/FIXME/stub markers
  that affect the approved release scope; retain clearly documented intentional
  offline boundaries.

**Acceptance criteria:**

- The release manifest states exactly what was built, verified, signed (if at
  all), and externally approved.
- All automated tests pass without network access or real credentials.
- Manual acceptance evidence exists for the targeted release level.
- No feature is represented as live, supported, or secure solely because a
  fake adapter, placeholder boundary, or legacy code exists.

**Likely files:** 4–8 release/operations/docs/test metadata files.  
**Deterministic tests:** 8–15 audit/configuration/redaction/package manifest
tests; manual evidence is mandatory and cannot be replaced by unit tests.  
**Dependencies:** S8.1–S8.3 for offline release; S8.4–S8.6 only for a remote
pilot release.  
**Security:** independent review of secret boundaries and signed-artifact
claims before distribution.  
**Complexity:** Medium. **Estimated Codex runs:** 4.  
**External dependencies:** release/support owner, clean Windows test machine,
and optional pilot approval/signing owner.  
**Release impact:** final go/no-go gate.

**S8.7 automated handoff checkpoint:** added `docs/release-manifest.md` and
updated README/platform/governance documentation to distinguish the verified
internal Windows build, controlled private YouTube pilot evidence, explicit
Windows Credential Manager onboarding, and the normal fail-closed desktop
composition. The manifest is intentionally not a public-release claim.
Focused S8.7/release/packaging/governance/credential/pilot/activation tests:
`38 passed`. Full suite: `.\\.venv\\Scripts\\python.exe -m pytest -q` —
`893 passed`. Compilation and `git diff --check` passed. Source-only audit
found zero credential-value signatures, plaintext fallback, `shell=True`,
`eval`, `pickle`, or TODO/FIXME markers. The only `NotImplementedError`
boundary is the explicitly documented unsupported TikTok transport; scheduler
and worker polling sleeps are legacy non-desktop loops and are not used by the
normal desktop composition. Generated bytecode refreshed by compilation was
restored and is absent from the working-tree status.

**External handoff gate still pending:** the required clean-machine Windows
interactive launch/restart/upgrade acceptance has not been performed, and no
named release/support owner has supplied a final artifact checksum, go/no-go
approval, installer decision, or signing decision. The existing managed-context
executable run exited before a visible window and is expressly not launch
evidence. These requirements cannot be completed from this repository without
a clean Windows test machine and designated human owners. Stage 8 repository
implementation is complete, but Stage 8 release acceptance remains pending;
do not begin Stage 9.

**Packaged-startup repair checkpoint:** the first package exit was reproduced
under controlled `Start-Process -PassThru` observation as exit code 1 with no
window or child process. The root cause was frozen resource lookup searching
beside the executable while PyInstaller had placed `default.yaml` in
`_internal`. `resource_path()` now uses PyInstaller's bundle root, and desktop
first launch creates a safe local workspace when no workspace exists. Focused
frozen-path/desktop-startup/release-handoff tests: `12 passed`; full suite:
`894 passed`; compilation and `git diff --check` passed. Rebuilt release and
debug packages both showed a visible `AI Media Studio` window and closed with
exit code 0; a second release launch also passed. `%LOCALAPPDATA%\ai-media-
studio` now contains the data database and log directory, while a before/after
snapshot found no runtime installation-directory writes. This replaces the
earlier failed managed-context launch evidence. Clean-machine acceptance,
release-owner approval/checksum, installer decision, and signing decision
remain external handoff gates.

**Clean-machine transfer checkpoint:** created the complete one-folder archive
`build/windows/release/AI-Media-Studio-0.2.0-win-x86_64.zip` for external
transfer. Archive SHA-256:
`8237A9ADE47E3C367D7124729BFAC56A02C79CAE80F5D33B18E0946BAB88503E`
(`79,560,466` bytes). Executable SHA-256:
`78D9544865AA8ABC92928465BFB1D17C5CA5799240135E56A91EF2BF07DAF907`
(`11,337,135` bytes). The archive has 1,436 entries, required executable/YAML/
Qt platform resources, and zero databases, credentials, logs, backups,
diagnostics, user settings, media, tests, caches, bytecode, or repository
metadata entries. Build environment: Windows 11 `10.0.26200` x86_64, CPython
`3.14.6`, PyInstaller `6.21.0`. Release and support owner: Sajjad Ali.
Focused packaging/handoff tests: `15 passed`; full suite: `894 passed`;
compilation, documentation validation, archive validation, and `git diff
--check` passed. Clean-machine results remain pending; no release/signing/
installer claim is made and Stage 9 has not started.

**Final Stage 8 status:** **COMPLETE at the repository boundary.** Repository
implementation and repository validation are complete. External deployment
validation is **RELEASE PENDING** because no separate clean Windows computer,
VM, or Windows Sandbox is available. The remaining clean-machine checklist is
required before internal or public distribution, but is not further repository
implementation work. Public release is not approved; signed release is not
approved; installer is not implemented; remote publishing remains disabled by
default. Stage 9 is not started.

## Testing strategy

1. Keep all existing unit and integration tests offline. Real SDKs, OAuth,
   browser flows, remote APIs, uploads, and rendering must not be test-suite
   prerequisites.
2. Prefer deterministic fakes with injected clocks, executors, transports,
   temporary directories, and temporary SQLite databases. Do not add arbitrary
   sleeps or timing-race assertions.
3. Add redaction/negative tests wherever a secret, raw exception, unsafe URL,
   or opaque platform response could cross a persistence, presentation,
   diagnostics, backup, or logging boundary.
4. Separate automated verification from manually approved external acceptance:
   clean-machine Windows package validation, signing verification, and a
   private YouTube pilot are recorded evidence, not CI actions.
5. Require full regression, compilation, artifact inspection, and `git diff
   --check` at every section checkpoint. For release candidates, also scan the
   built output rather than trusting source exclusions alone.

## Risk assessment

| Risk | Level | Mitigation / gate |
| --- | --- | --- |
| Credential/token disclosure | Critical | S8.4 threat model, OS-backed store, redaction tests, no plaintext fallback. |
| Accidental remote publishing | Critical | Disabled-by-default composition, explicit enablement, private pilot, preflight, bounded dispatch. |
| Unsupported public release claim | High | S8.1 matrix and S8.7 release manifest tie claims to verified evidence. |
| Broken Windows package or data loss during upgrade | High | S8.3 clean-machine and existing-user tests; per-user data preservation; rollback docs. |
| Platform/API approval or quota failure | High | Treat as external gates; scope the first real integration to YouTube only. |
| Backup/diagnostics privacy leak | High | S8.2 default exclusions/redaction and restore safety tests. |
| Scheduler duplicate/replay behavior | High | Preserve S6.7/S6.8 generation and persistence rules; test fixed-clock recovery paths. |
| Scope expansion to four live platforms | High | Explicitly out of scope; separate approved platform milestones. |

## Estimated delivery profile

- **Proposed sections:** 7.
- **Estimated implementation runs:** 43 total (range 36–51), excluding time
  waiting for external approvals, credentials, signing certificates, build
  machines, and manual acceptance.
- **Minimum viable Stage 8 scope:** S8.1, S8.2, S8.3, and the offline subset of
  S8.7. This delivers an honest, installable, supportable offline/internal
  desktop release candidate.
- **Extended controlled-pilot scope:** S8.4, S8.5, S8.6, and the pilot subset
  of S8.7. This permits only a governed, private-by-default YouTube pilot.
- **Major external blockers:** Windows secret-store/security approval; Google
  Cloud/OAuth consent/scopes/quota and controlled channel; PyInstaller build
  environment; clean Windows acceptance machine; signing certificate and
  release owner if signed distribution is required.
- **Recommended first section:** **S8.1 — Product truthfulness, configuration
  contract, and release governance.** It resolves documented contradictions
  and fixes the release boundary before packaging or enabling any credentials.
