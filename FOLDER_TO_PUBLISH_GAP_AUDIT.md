# Folder-to-Publish Product Readiness Audit

## Decision summary

**Audited workflow:** choose a Windows folder of videos, process its unprocessed
files into short-form publishable assets, produce metadata, schedule at 09:00,
13:00, 17:00, and 19:00, publish safely to connected platforms, and show the
whole outcome in one desktop workflow.

**Repository-only completion for that workflow: approximately 24%.** This is a
workflow estimate, not a claim about the quality or completion of the existing
Stages 1–10. The repository has durable local media, editing, queue, account,
and metadata foundations. The critical connections that make the requested
product automatic—folder ingestion, transcription/analysis, rendering,
connected platform transports, and an offline-capable dispatch host—are absent,
deliberately disabled, or not wired into the desktop runtime.

**Product status:** do not describe the application as “folder to publish” yet.
It can currently support manual local media import and editing-related workflow,
offline Mock metadata assistance, local queue/schedule intent, and governed
account state. It cannot autonomously transform a folder into remotely scheduled
social posts.

This audit is based on the current desktop composition and repository evidence;
it does not infer success from tests using fake adapters or from historical
private-pilot records.

The required workflow also includes explicit, many-to-many routing from source
folders to exact destination accounts. That routing is not represented by the
current local media, account, or queue records and materially lowers the
end-to-end completion estimate.

## Evidence reviewed

- `README.md`, `docs/architecture.md`, `docs/platform-support.md`,
  `docs/scheduling.md`, release/governance/build documentation, and Stage 5–10
  trackers.
- Desktop entry, bootstrap, composition, main-window navigation, GUI pages, and
  injected application services.
- Media import/probe, editing/render, AI, account, queue, scheduler, and
  platform modules plus focused test coverage.

Important current runtime facts:

- `DesktopBootstrap` composes `FilesystemMetadataProbe`, not the richer FFprobe
  path, for ordinary imports.
- The desktop’s `PublishingOrchestrator` receives no adapters and
  `allow_dispatch=False`; the scheduler is supplied a preflight callback that
  always returns false. Remote dispatch is therefore intentionally fail-closed.
- `AccountConnectionController` is composed with an empty adapter mapping.
- `AiEngine` is composed offline-first with deterministic `MockAiProvider`.
  Hosted providers are placeholders; metadata is useful offline assistance, not
  automatic video understanding.
- `RenderExecutor` and FFmpeg planning exist as reusable code, but they are not
  composed as a desktop render worker/output workflow.

## Capability matrix

| Requested capability | Classification | Repository evidence and practical result |
| --- | --- | --- |
| Select a source folder | **4 — Missing** | Media Library uses a file picker (`getOpenFileNames`), not a folder picker or persisted folder source. |
| Scan folder / retain unprocessed selection | **4 — Missing** | No source-folder record, scan cursor, file-discovery policy, watcher, or processed-source ledger exists. |
| Multiple connected accounts per platform | **3 — Partial/scaffold** | Account and credential boundaries exist, but normal desktop composition supplies no active adapters and has no account-to-folder routing model. |
| Explicit source-folder to account routing | **4 — Missing** | There is no persisted many-to-many mapping, mapping-specific enablement, or mapping-specific source processing state. |
| Per-account schedules, profiles, presets, and queue history | **4 — Missing** | Profiles, schedules, editing models, and queues exist independently; no single route binds their configuration to an exact destination identity. |
| Manual media import and managed local storage | **1 — Production-ready and GUI-connected** | Media Library, batch import controller, Media Import Service, Media Asset repository, and workspace-managed storage are composed. |
| Technical video inspection | **3 — Partial/scaffold** | Probe abstractions and FFprobe work exist, but normal desktop import uses filesystem-only metadata; no production stream-analysis policy is connected. |
| Transcription | **4 — Missing** | Subtitle models exist, but no transcription provider, job, transcript persistence, or UI workflow was found. |
| Detect strong moments / rank clips | **3 — Partial/scaffold** | Editing AI contracts (`FaceObservation`, `ClipScore`, recommendations) exist; no analyzer is composed or used to create clips. |
| Create/edit timeline clips | **1 — Production-ready and GUI-connected** | Editing-domain models, persistence, editor/project workflow, and exact timing foundations exist; this is manual rather than automatic clip selection. |
| Generate hooks | **3 — Partial/scaffold** | Channel Profile and deterministic Mock metadata can produce text guidance; no timed hook-selection/render workflow exists. |
| Subtitle cues / timing persistence | **2 — Implemented but not integrated** | Subtitle track/cue domain and persistence exist, but no automatic cue generation or end-to-end subtitle output pipeline is composed. |
| Burn in subtitles or create sidecars | **3 — Partial/scaffold** | Export-plan contracts exist; no user-facing render/output completion path was found. |
| Face-focused reframe | **3 — Partial/scaffold** | Face observation contracts exist, with no detector/tracker or reframe execution pipeline. |
| Platform aspect ratio presets | **2 — Implemented but not integrated** | Editing/FFmpeg planning can represent output choices, but no unified platform-output pipeline connects it to selected posts. |
| Execute FFmpeg renders | **2 — Implemented but not integrated** | `RenderExecutor` can execute a planned FFmpeg command safely; desktop composition does not own/launch it for a real render queue. |
| Derived-output management | **3 — Partial/scaffold** | Media storage and render-job boundaries exist, but no complete source → derivatives → publishable-output lineage. |
| Automatic metadata from media/transcript | **3 — Partial/scaffold** | Metadata Studio is GUI-connected, typed, and deterministic offline, but requires manual topic/source text and has no video/transcript handoff. |
| Creative AI quality | **3 — Partial/scaffold** | Mock is intentional/offline-only. Hosted providers, credentials, and transports are disabled. |
| YouTube account onboarding | **3 — Partial/scaffold** | Windows Credential Manager/reconnect and historical pilot controls exist, but normal desktop adapters/dispatch remain disabled. |
| Facebook / Instagram accounts | **5 — Blocked external** | Local boundaries exist, but no configured Graph transport or approved integration is present. |
| TikTok account and publishing | **5 — Blocked external** | A worker/boundary exists but no implemented transport. Platform authorization and supported flow must be confirmed. |
| Queue, retry, duplicate protection | **1 — Production-ready and GUI-connected (local intent)** | Durable queue, attempts, recovery, retry, and UI/state controls are present. This does not imply actual remote submission. |
| Local schedule records | **1 — Production-ready and GUI-connected (local intent)** | Durable scheduling models/controllers exist. |
| Scheduled posting while laptop is off | **4 — Missing** | Scheduler is deliberately local/no-thread and needs a live process to tick. No cloud/Windows service or verified platform-native schedule execution is configured. |
| Platform-native scheduled posts | **5 — Blocked external** | Requires each platform’s current API capabilities, permissions, review, and account eligibility; none is wired. |
| Publish / record remote IDs / recover ambiguity | **3 — Partial/scaffold** | Safe local audit/recovery concepts and legacy/pilot evidence exist; production desktop transports are disabled and unconfigured. |
| One coherent folder-to-publish GUI | **4 — Missing** | Current navigation exposes separate Media Library, Editor, Metadata Studio, Queue, Schedules, and Accounts pages. No orchestration page/workflow links them. |

## Mandatory multi-account folder-routing model

Multi-account routing is a core product requirement, not an optional extension.
The persisted model must express this exact route:

```text
Source Folder -> Connected Account -> Platform -> Channel Profile
              -> Schedule -> Editing Preset
```

Each destination uses its stable, platform-provided account/page/channel ID as
the identity key. Display names are presentation-only and cannot be used for
routing, credentials, duplicate prevention, defaulting, or recovery. A route is
an explicit mapping between one persisted source folder and one exact connected
destination account. It must support examples such as `D:\Videos\YouTube_Channel_A`
to YouTube Channel A, `D:\Videos\Facebook_Page_A` to Facebook Page A, and a
separate folder for each Instagram or TikTok account.

### Required data model and invariants

1. Support multiple accounts on every supported platform; allow one account to
   consume multiple folders and one folder to intentionally serve multiple
   accounts. Every many-to-many association is explicit and user-created.
2. Store one routing mapping with immutable mapping ID, workspace ID, folder ID,
   connected-account ID, stable destination ID, platform, enabled/paused state,
   creation/update/audit metadata, and a retirement policy that preserves
   history.
3. Each mapping owns or explicitly references independent Channel Profile,
   schedule policy, editing preset, hook style, subtitle style, aspect ratio,
   and metadata defaults. Resolve these by mapping ID at job creation and record
   a safe immutable configuration snapshot/version for recovery.
4. Source-file processing state is **per mapping**, not global: discovered,
   queued, processing, rendered, scheduled, published, failed, skipped, and
   duplicate. Pausing/removing a mapping stops new work but never deletes
   historical mapping, queue, attempt, or audit records.
5. Duplicate identity must include source fingerprint, mapping ID, exact
   destination account ID, platform, and output/attempt identity. The same
   video cannot create a second post for one mapping/account, but may create a
   distinct job for another account only when an explicit mapping authorizes it.
   Remote post ID and publication state remain tied to that destination.
6. Credential references, refresh permissions, rate limits, disconnected state,
   errors, retries, and transport activation are isolated by exact connected
   account identity. A credential reference for Account A must never be selected
   for Account B, even if both share a platform and display name.
7. Every restart reconstructs mapping-specific work and preserves idempotency. A
   mapping change cannot silently retarget already-created jobs.

### Required GUI workflow

Create an **Accounts & Folder Mappings** workflow, linked from the primary
Folder-to-Publish experience, where a user can:

- connect/reconnect an account and see platform plus verified stable identity;
- choose a source folder, Channel Profile, editing preset, hook/subtitle style,
  aspect ratio, metadata defaults, and schedule policy;
- enable, pause, edit, or retire a mapping with confirmation;
- see mapping-specific next scheduled video, queue, remote-publication history,
  warnings, and disconnected/paused state; and
- detect conflicting folders, duplicate mappings, invalid destination identity,
  unavailable credentials, and output collisions before start.

The page must never infer a broadcast route from all connected accounts. The
primary Start Automation action processes each enabled mapping independently.
Account/profile changes or reconnects must not create a mapping or retarget
historic work.

## What currently works in the desktop application

The following are usable, GUI-connected foundations and should be reused rather
than replaced:

1. Workspace-scoped SQLite persistence, migrations, backup/recovery and desktop
   composition patterns.
2. File-based Media Library import, duplicate-aware local asset handling,
   selection/filter/sort/details, and worker-backed import UI.
3. Editing projects, rational timeline timing, track/clip persistence, subtitle
   cue persistence, and Editor navigation.
4. Offline Channel Profiles and AI Metadata Studio using one injected `AiEngine`
   and deterministic `MockAiProvider`—no network or credential requirement.
5. Durable local publishing queue/schedules, retry/cancel/recovery state,
   idempotency-oriented orchestration abstractions, account readiness UI, and
   security/governance controls.
6. Existing Windows Credential Manager boundary and explicit, fail-closed
   remote-publishing policy.

## Must-not-claim constraints

- A connected-looking account, queue record, schedule record, fake adapter test,
  or legacy YouTube pilot is **not** a general production publishing capability.
- The current scheduler cannot post while the laptop/application is off.
- The local Mock provider is deterministic and offline, but it does not
  transcribe, understand video, or provide production creative quality.
- There is no current real Facebook, Instagram, or TikTok transport in the
  normal desktop composition.
- Packaging evidence does not substitute for clean-machine acceptance,
  code-signing, installer, update, or support operations.

## Finite implementation plan

The plan intentionally uses small, independently verifiable tasks. Each coding
task must preserve the existing single composition root, workspace scope,
Windows Credential Manager boundary, queue/orchestrator identity rules, and
offline-safe defaults. No task may make remote dispatch default-on.

### Foundation and local automation

#### FP-01 — Folder-source and automation-run persistence

**Type:** Coding. **Depends on:** current media/workspace persistence.

**Status:** Complete on `product/folder-to-publish`; focused routing and affected
persistence regression coverage passed (29 tests), compilation passed, and
`git diff --check` passed. FP-02A is now the earliest incomplete coding task.

- Add additive migrations and typed domain records for a folder source, source
  file fingerprint, source-folder/account mapping, mapping-specific processing
  state, automation run, derived output, and safe audit references.
- Make the mapping many-to-many and explicit. It must bind a folder to one exact
  stable connected-account identity and independently reference Channel Profile,
  schedule, editing preset, hook/subtitle styles, aspect ratio, metadata
  defaults, and enabled/paused status.
- Define deterministic state transitions, idempotency keys, ownership, deletion
  rules, and recovery/rollback behavior. Duplicate identity must include source
  fingerprint, mapping ID, account ID, platform, and output/attempt identity.
- Never store media bytes, secrets, raw provider output, or arbitrary exception
  objects in these records.

**Acceptance:** two workspaces cannot see each other’s sources/runs/mappings;
repeated scan does not create duplicate source records for the same mapping;
the same source can create a job for a different account only through an
explicit mapping; restart reconstructs state; pause/retire stops new jobs but
retains history; foreign-key/rollback tests pass. **Tests:** repository,
migration, routing-identity, and domain tests.

#### FP-02A — Accounts & Folder Mappings service and GUI

**Type:** Coding. **Depends on:** FP-01 and existing account/profile services.

**Status:** Complete on `product/folder-to-publish`; focused routing/service and
headless GUI coverage passed (8 tests), compilation passed, and `git diff --check`
passed. FP-02 is now the earliest incomplete coding task.

- Create one injected application service and PySide6 workflow for listing exact
  platform identities and creating/editing/enabling/pausing/retiring mappings.
- Prevent duplicate active mappings for the same folder/account/destination;
  detect folder/output conflicts without forbidding intentional shared-folder
  routes. Preserve account isolation, credential-reference boundaries, and
  mapping-specific queue/history views.
- Provide mapping-specific next schedule, selected profile/preset metadata, and
  safe validation errors. Do not create repositories or sessions in widgets.

**Acceptance:** a user can map Folder A only to Account A and Folder B only to
Account B, intentionally add a shared folder route, and observe independent
configuration/state. A profile or reconnect update never silently retargets a
mapping. **Tests:** composed temporary-database GUI/application integration
tests, including stable-ID rather than display-name matching.

#### FP-02 — Folder picker, scan, and unprocessed-file policy

**Type:** Coding. **Depends on:** FP-01 and FP-02A.

**Status:** Complete on `product/folder-to-publish`; focused scanner and
Accounts & Folder Mappings GUI coverage passed (4 tests), compilation passed,
and `git diff --check` passed. FP-03 is now the earliest incomplete coding task.

- Add a folder selection page/control and explicitly scoped scan action; do not
  silently watch folders at startup.
- Discover supported regular files deterministically, excluding managed output
  roots and ignored files; mark only approved, unprocessed files selectable.
- Provide a truthful empty/error state for unavailable folders, permissions,
  duplicates, and files changing during scan.

**Acceptance:** selecting a folder produces a reviewed list; re-scan preserves
processed history; cancelled scan makes no partial state; UI remains responsive.
**Tests:** scanner/service plus minimal Qt integration tests using temp folders.

#### FP-03 — Production media eligibility and technical probe composition

**Type:** Coding. **Depends on:** FP-02; external FFmpeg/FFprobe availability.

**Status:** Complete on `product/folder-to-publish`; media probe coverage passed
(186 tests), combined scanner/probe coverage passed (189 tests), compilation
passed, and `git diff --check` passed. FP-04 is now the earliest incomplete task.

- Compose the existing FFprobe-capable probe behind a safe filesystem fallback.
- Record duration, streams, dimensions, frame rate, codecs, warnings, and
  eligibility without treating guessed data as complete.
- Establish supported input policy and UI-visible remediation for unsupported or
  corrupt media.

**Acceptance:** desktop imports have verified technical metadata when FFprobe is
available and an explicit degraded state otherwise. **Tests:** faked process
responses; no real external binary required in unit tests.

#### FP-04 — Transcript acquisition boundary and persistence

**Type:** Coding. **Depends on:** FP-03; EXT-02.

**Status:** Complete on `product/folder-to-publish`; focused transcript contracts
and persistence coverage passed (2 tests), compilation passed, and `git diff
--check` passed. FP-05 is now the earliest incomplete coding task.

- Create one injected transcript engine contract, deterministic fake/local test
  implementation, transcript/cue persistence, cancellation, failures, and
  language selection.
- Do not put a model/client directly in a widget or persist raw credentials.

**Acceptance:** a selected asset yields versioned transcript/cues or an
actionable unavailable-engine state; restart/retry do not duplicate cues.

#### FP-05 — Deterministic moment analysis and clip proposals

**Type:** Coding. **Depends on:** FP-04.

**Status:** Complete on `product/folder-to-publish`; all four focused moment
analysis tests passed individually and together after deterministic SQLite
engine disposal in the persistence tests. Compilation and `git diff --check`
passed. FP-06 is now the earliest incomplete coding task.

- Use transcript/timing plus the existing editing-AI contracts to generate
  explainable ranked clip proposals; permit review before any render.
- Include a deterministic heuristic baseline so offline workflow remains usable.

**Acceptance:** same input yields the same ranked proposals; user can accept,
  edit, reject, and rerun without corrupting the source timeline.

#### FP-06 — Short-form edit-plan builder

**Type:** Coding. **Depends on:** FP-05.

**Status:** Complete on `product/folder-to-publish`; deterministic,
non-destructive short-form edit-plan construction with exact rational timing,
presets, crop/subtitle/hook choices, and source/proposal provenance is covered
by focused tests. FP-07 is the next eligible task.

- Build non-destructive derived editing projects from approved proposals.
- Add platform presets, hook placement, crop/aspect configuration, subtitle
  sidecar/burn-in choices, and provenance from source to plan.

**Acceptance:** every proposed short has exact rational timing and a user-editable
project; no source media is modified.

#### FP-07 — Real render worker and output lineage

**Type:** Coding. **Depends on:** FP-06; EXT-01.

**Status:** Complete on `product/folder-to-publish`; EXT-01 was validated with
FFmpeg/FFprobe 9.0 in a development-only process configuration. Deterministic
render tests and a temporary real render/probe test passed; no machine-specific
tool paths are persisted. FP-08 is the next eligible task.

- Compose the existing `RenderExecutor` into a single worker-backed render
  service and durable render/output queue; use managed temporary paths,
  atomic promotion, cancellation, retry, cleanup, and output validation.
- Link a derived output to source, edit plan, preset, render result, and hash.

**Acceptance:** a test video produces a valid managed derivative; cancellation
and failed renders leave no final partial output; restart/retry is idempotent.

#### FP-08 — Subtitle output and accessibility delivery

**Type:** Coding. **Depends on:** FP-04 and FP-07.

**Status:** Complete on `product/folder-to-publish`; deterministic accessible
SRT/VTT sidecars, workspace-scoped subtitle-artifact lifecycle persistence, and
Windows-safe burn-in argument planning are covered by focused tests. FP-09 is
the next eligible task; automatic transcript acquisition remains dependent on
EXT-02.

- Generate reviewed subtitle sidecars and, where selected, FFmpeg burn-in plans.
- Preserve exact cue timings; validate readable outputs and accessibility labels.

**Acceptance:** sidecar/burn-in choices yield the specified artifact and no
timing conversion to floats.

#### FP-09 — Optional face detection and reframe capability

**Type:** Coding. **Depends on:** FP-06; EXT-02 or an approved local detector.

**Status:** Complete on `product/folder-to-publish`; a capability-gated detector
boundary and manual crop fallback are tested. No detector is configured or
claimed; EXT-02 remains required for real face-focused reframing. FP-10 is the
next eligible task.

- Add one capability-gated local detector/tracker boundary, deterministic fake
  tests, manual crop fallback, and truthful “not available” status.

**Acceptance:** the application never claims face-focused reframing without a
configured detector; manually chosen crop remains usable.

### Unified user workflow and scheduling

#### FP-10 — Automatic metadata handoff

**Type:** Coding. **Depends on:** FP-04 through FP-08.

**Status:** Complete on `product/folder-to-publish`; approved mapping-scoped
transcript, proposal, and rendered-output context creates editable per-platform
typed metadata drafts through the existing single `AiEngine`. Prompts and raw
provider responses are not persisted. Provider unavailability yields explicit
local-edit remediation; FP-11 is the next eligible task.

- Feed approved transcript/clip/output context into existing typed Metadata
  requests; retain visible manual editing and the current offline Mock fallback.
- Keep all generation through the single `AiEngine` and never persist prompts or
  raw responses by default.

**Acceptance:** generated assets populate editable per-platform metadata without
manual copy/paste; unavailable AI produces safe local fallback/remediation.

#### FP-11 — Folder-to-Publish workflow controller and page

**Type:** Coding. **Depends on:** FP-01 through FP-10.

**Status:** Complete on `product/folder-to-publish`; the desktop workflow page
uses the single injected routing/scanning composition for an explicit mapping,
shows mapping-scoped source state, runs scan/start work off the GUI thread, and
supports pause/resume/refresh without starting remote publishing. Repeated
starts reuse the active mapping run; FP-12 is next.

- Add one guided desktop workflow connecting source folder, selected files,
  analysis, review, render, metadata, account target, and queue creation. It
  must enumerate enabled mappings and process every mapping independently rather
  than broadcasting selected files to all connected accounts.
- It must expose state/progress/errors and link to existing specialist pages
  without creating feature-local repositories/services.

**Acceptance:** a user can complete a local folder → reviewed outputs → queued
intent flow from one screen for each explicit mapping; Folder A cannot create a
job for Account B without an A-to-B mapping; no hidden background publish action
occurs.

#### FP-12 — Slot planner and truthful scheduling policy

**Type:** Coding. **Depends on:** FP-11.

**Status:** Complete on `agent/fp-12-slot-planner`; deterministic mapping-scoped
default/custom slot planning, timezone and DST behavior, exact account isolation,
and truthful local-only/platform-native reliability labels are covered by 12
focused tests. Compilation and `git diff --check` passed. FP-13 is next.

- Implement a timezone-explicit planner for 09:00, 13:00, 17:00, and 19:00;
  define DST, conflicts, missed slots, editing, and one-output-per-slot rules.
- Resolve schedule/timezone by mapping ID, so different accounts and folders
  receive independent schedules even on the same platform.
- Clearly label local-only versus platform-native schedules. A local schedule
  must say it needs the desktop/service running.

**Acceptance:** planner is deterministic under an injected clock; no schedule is
presented as laptop-off reliable until a native/hosted executor is confirmed.

### Remote delivery, only after local pipeline is safe

#### FP-13 — Governed transport activation framework integration

**Type:** Coding. **Depends on:** FP-11/FP-12 and relevant external approvals.

**Status:** Complete on `agent/fp-13-governed-dispatch`; exact mapping,
account, destination, source, derived-output hash, opaque credential reference,
transport readiness, and explicit confirmation are revalidated before the
existing persisted activation gate permits dispatch. Startup/reconnect/restore
remain fail-closed. Focused governance coverage passed (30 tests), compilation
passed, and `git diff --check` passed. Platform activation still requires the
applicable external approvals; FP-14 through FP-16 are next where authorized.

- Extend existing S8 activation/kill-switch/per-account policy to derived-output
  eligibility and an explicit user confirmation step. Bind activation and every
  credential/transport lookup to the mapping’s exact stable destination ID.
- Require a valid credential reference, approved account/channel, transport
  readiness, and audit intent before any dispatch.

**Acceptance:** reconnect, startup, restore, or migration never enables a
transport; deactivation is immediate, persistent, and idempotent.

#### FP-14 — YouTube adapter integration and native schedule mapping

**Type:** Coding + EXT-03/EXT-07. **Depends on:** FP-13.

**Offline-safe progress:** A fail-closed local integration maps typed YouTube
native-schedule intents and reports adapter readiness without constructing a
Google client, reading credentials, or enabling dispatch. The governed remote
activation and live controlled-account acceptance remain pending FP-13 and
EXT-03/EXT-07.

- Adapt the existing legacy YouTube service through the current adapter/
  orchestrator contract, not a parallel publishing path.
- Map privacy/native scheduled publish only after a governed test plan; persist
  safe remote IDs and ambiguous outcomes, with no automatic retry after an
  ambiguous remote completion.

**Acceptance:** private controlled-account tests prove upload, remote identity,
idempotency, cancellation boundary, recovery, and schedule semantics.

#### FP-15 — Facebook and Instagram approved Graph adapters

**Type:** Coding + EXT-04/EXT-07. **Depends on:** FP-13.

**Offline-safe progress:** Separate Facebook Page and Instagram Professional
account integrations declare exact destination and scheduling capabilities,
enforce stable account/destination identity, and remain dispatch-disabled with
no credential, SDK, HTTP, or upload surface. Controlled Meta pilots remain
pending EXT-04 and EXT-07.

- Implement separately configured, capability-declared official Graph adapters;
  enforce Page/Professional-account rules and platform-specific media/metadata
  validation.

**Acceptance:** fake adapter tests plus approved non-public/test-account pilot;
unsupported schedules are rejected rather than simulated as successful.

#### FP-16 — TikTok approved transport adapter

**Type:** Coding + EXT-05/EXT-07. **Depends on:** FP-13.

**Offline-safe progress:** A creator-info-driven TikTok integration validates
stable account/creator identity, explicit privacy selection, interaction
capabilities, media limits, music-use consent, and user confirmation. It
declares Direct Post, draft upload, and native-scheduling capabilities while
exposing no credential, SDK, HTTP, transfer, or submit surface. Controlled
TikTok pilots remain pending EXT-05 and EXT-07.

- Implement only the official approved product/API flow allowed for the account;
  preserve its current unconfigured boundary until then.

**Acceptance:** real capability/visibility/schedule constraints are reflected in
the UI and tested through deterministic fakes plus authorized pilot evidence.

#### FP-17 — End-to-end dispatch observability and duplicate recovery

**Type:** Coding. **Depends on:** FP-14–FP-16.

**Offline-safe progress:** Complete on `agent/fp-17-dispatch-observability`.
A transport-neutral atomic journal records exact output/account/platform/attempt
identity, immutable transitions, safe remote references, duplicate and callback
handling, restart reconstruction, and explicit retry decisions. The operator
recovery screen blocks automatic retry after ambiguous completion and explains
which exact destination must be inspected. No platform transport, credential
lookup, or activation behavior is enabled by this work.

- Provide unified output-level status, safe remote IDs/URLs where permitted,
attempt history, immutable audit transitions, safe retry choices, and an
operator recovery screen.
- Extend idempotency from queue intent to source fingerprint, mapping ID,
  derivative hash, exact account/destination identity, platform, and remote
  attempt identity. Expose mapping-specific failures, retries, and rate limits.

**Acceptance:** duplicate clicks/restarts/callbacks cannot create an unobserved
second post; ambiguous remote state blocks automatic retry and tells the user
what to inspect.

#### FP-18 — Product readiness, packaging, and end-to-end regression suite

**Type:** Coding/release. **Depends on:** FP-01 through FP-17, including FP-02A.

**Offline-safe progress:** Complete on `agent/fp-18-product-readiness`.
Version 0.3.0 includes a deterministic two-folder/two-account acceptance fixture
that verifies mapping isolation, source immutability, derived-output lineage,
durable dispatch reconstruction, and duplicate blocking without network access.
The Windows release workflow runs focused and full regressions, compilation,
wheel creation, operational-data exclusion, and diff validation. A machine-
readable manifest and operator handoff document state every remaining external
gate; live publishing is deliberately blocked pending those approvals.

- Add a fully offline deterministic E2E fixture (folder → output → mocked
platform record) and a separately gated live-pilot protocol.
- Update operator docs, diagnostics/redaction, backup/recovery, Windows build
evidence, release manifest, and clean-machine acceptance package.

**Acceptance:** packaging/startup remains offline-safe; no test invokes a real
transport; release documentation makes all external conditions explicit.

## One-time external setup and decision tasks

These are not code defects. Their completion must be evidenced locally without
copying secrets into the repository.

| ID | External task | Why it is required |
| --- | --- | --- |
| EXT-01 | Install/configure approved FFmpeg and FFprobe on supported Windows machines. | Rendering and technical media inspection require executables. |
| EXT-02 | Select, license, install, and validate a local transcription/face-analysis engine or approve a hosted AI alternative and its operating budget. | There is no transcript or face detector in the product. |
| EXT-03 | Google Cloud project, YouTube Data API, desktop OAuth client, consent/scopes, quota, terms, controlled channel, and any verification/review. | Required for governed YouTube dispatch and native schedule validation. |
| EXT-04 | Meta developer/business setup, Page and Instagram Professional account linkage, app review/permissions, test accounts, and policy approval. | Required before official Facebook/Instagram transport can exist. |
| EXT-05 | TikTok developer/product approval, eligible account, scopes, test flow, and content-posting policy confirmation. | The current transport is intentionally unimplemented. |
| EXT-06 | Decide whether real creative AI is required, choose provider/local model, approve cost/data-retention policy, and onboard credentials only through Windows Credential Manager. | Mock is not production creative intelligence. |
| EXT-07 | Verify current platform-native scheduling capabilities and limits for each approved account/API product. | Laptop-off reliability cannot be claimed from local queue records. |
| EXT-08 | Provide harmless licensed test videos, expected outputs, publishing approvals, visibility rules, and a rollback/operator owner. | Required for real pilots without risking public content or copyright. |

## Dependency order

```text
FP-01 → FP-02A → FP-02 → FP-03 → FP-04 → FP-05 → FP-06 → FP-07 → FP-08
                                           └────→ FP-09
FP-04 + FP-07 + FP-08 → FP-10 → FP-11 → FP-12 → FP-13
FP-13 + EXT-03/07 → FP-14 ┐
FP-13 + EXT-04/07 → FP-15 ├→ FP-17 → FP-18
FP-13 + EXT-05/07 → FP-16 ┘
```

Do not start a platform adapter before FP-13 establishes common derived-output
and exact-account governance. Do not promise laptop-off schedules before EXT-07 verifies a
platform-native schedule or an explicitly approved always-on dispatcher is
designed and operated.

## Required end-to-end acceptance test

The final product test must be split into safe deterministic and live-pilot
layers.

### Deterministic offline acceptance

1. In a temporary workspace, choose two fixture folders with different videos,
   plus an unsupported file and a duplicate. Create Folder A -> Account A and
   Folder B -> Account B mappings with different profiles and schedules.
2. Scan, choose only unprocessed supported files, and prove Folder A creates no
   job for Account B and Folder B creates none for Account A. Add one explicit
   shared-folder mapping and prove that it is the only permitted cross-account
   route.
3. Inspect eligibility, produce transcript/proposals, approve clips, create
   subtitle/aspect edit plans, and render managed outputs with a fake FFmpeg
   execution boundary where required.
4. Generate editable metadata through the injected Mock provider, resolve it by
   mapping, schedule across 09:00/13:00/17:00/19:00 with an injected
   timezone/clock, and create queue intent using fake platform adapters.
5. Exercise account-specific restart, cancellation, pause/remove mapping,
   duplicate-click, persistence rollback, late-callback, ambiguous-completion,
   disconnected account, rate-limit, and recovery paths.
6. Assert per-account duplicate prevention, exact output lineage, source
   immutability, no secret/log leakage, and independent workflow state per
   workspace and mapping.

### Controlled live acceptance (only after all external gates)

1. Use one authorized private/unlisted YouTube test channel, then separately
   approved non-public/test-account flows for Meta/TikTok when available.
2. Confirm activation gates, kill switch, selected account binding, derived
   output hash, private visibility, one submission, remote ID, and audit record.
3. For each platform, prove native scheduling with the platform’s documented
   behavior, or label it desktop-running-only and reject “laptop off” claims.
4. Test cancellation/retry only with non-public harmless media; do not create
   public posts or automatic retries after ambiguity.

## Definition of product complete

The requested product is complete only when all FP-01 through FP-18, including
mandatory FP-02A, have passed their focused and full regression suites, all
applicable EXT gates have authorized evidence, and a user can execute the
unified GUI workflow without manual cross-page reconstruction. Completion also
requires explicit many-to-many folder-to-account mappings, stable destination
identity, per-mapping profiles/presets/schedules/state, and tested isolation:
Folder A must never reach Account B without an explicit mapping, while an
explicit shared-folder mapping remains supported. Every selected platform must
have a truthful delivery status. “Schedule while the laptop is off” is complete
only for a verified platform-native schedule or a separately approved, monitored
always-on service; the present desktop scheduler does not meet that condition.

## Scope guardrails

- Retain one desktop composition root, one `AiEngine`, one provider registry,
  current repositories, and the current publishing queue/orchestrator.
- Keep all credentials as opaque Windows Credential Manager references; never
  add plaintext config/database/log/diagnostic/backup storage.
- Keep local and remote operations opt-in, auditable, cancelable, and fail-closed.
- Do not add a cloud dispatcher, browser automation, vendor SDK, payment system,
  social inbox/analytics, or public bulk-posting behavior without a separate
  approved stage and external review.
- Preserve Stage 1–10 behavior and migrate additively.

## Totals and next action

- **Coding tasks:** 19 (FP-02A is a mandatory routing task).
- **One-time external setup/approval tasks:** 8.
- **Immediate recommended starting task:** FP-01 — Folder-source,
  account-mapping, and automation-run persistence. It creates the durable
  routing identity and idempotency boundary every later scanner, render,
  schedule, and publish operation needs.
- **Primary blockers:** missing transcription/render composition and unavailable
  approved remote transports; platform-specific API approval/scheduling policy;
  no current laptop-off executor.
