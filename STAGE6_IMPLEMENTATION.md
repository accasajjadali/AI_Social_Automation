# Stage 6 implementation tracker

## Title

**Social Platform Connections and Safe Publishing Foundation**

Stage 6 establishes a local, testable publishing architecture. Automated
implementation and tests must never perform a real upload, live post, OAuth
flow, credential access, or network request.

## Execution rules

- Complete one small subsection per execution, including focused tests.
- Keep business logic Qt-free; widgets render immutable state and forward
  injected actions only.
- Reuse the Stage 5 composition root, error handling, shutdown lifecycle,
  settings, repositories, exact timing types, and render-queue patterns.
- Do not commit, push, start Stage 7, access credentials, or make network
  calls without explicit approval.
- At a section checkpoint run focused tests, `pytest -q`, compilation, and
  `git diff --check`; restore generated artifacts only.

## Approved scope

- [x] **S6.1 Publishing domain models** — immutable Qt-free validated models
  for platform identity, account/media references, post drafts, caption,
  hashtags, scheduled publication, status, and attempt/result. No raw
  credentials, Qt, network dependencies, mutable canonical dictionaries, or
  fake production identities.
  - [x] **S6.1a Platform and publication-status value objects.** Define only
    supported platform identity and publication-status enums/value objects;
    require deterministic equality and explicit validation.
  - [x] **S6.1b Account/media reference values.** Add immutable local-only
    account and selected-media reference/value models with strict validation.
  - [x] **S6.1c Post draft, caption, hashtag, and selected-platform
    composition.** Add immutable validated draft/value models without
    scheduling, persistence, or adapter calls.
  - [x] **S6.1d Scheduling and attempt/result domain models.** Add immutable
    scheduled-publication and publication-attempt/result models only; no next
    run calculation or execution.
  - [x] **S6.1e Section checkpoint.** Review all S6.1 requirements; run
    focused tests, full regression, compilation, and diff check.

- [x] **S6.2 Credential abstraction** — Qt-free credential reference,
  availability, retrieval, and removal boundaries with fakes for tests. Widgets
  never read credentials; raw secrets are never stored, logged, or presented.
  No real OS credential access or OAuth in this section.
  - [x] **S6.2a Credential reference and availability contracts.** Define
    secret-free immutable references and Qt-free availability boundary only.
  - [x] **S6.2b Retrieval/removal contracts and fake provider.** Define strict
    boundaries and test fakes without an OS credential implementation.
  - [x] **S6.2c Section checkpoint.** Review and run focused/full verification.

  **Completed:** secret-free immutable credential references, availability and
  retrieval results, provider protocols, and an in-memory fake. Credential
  material is redacted from string and representation output; no operating
  system credential store, network, or OAuth code was added. Focused tests:
  102 passed. Full checkpoint: 746 passed, compilation and diff check passed.

- [x] **S6.3 Platform adapter contracts** — injected Facebook, Instagram,
  YouTube, and TikTok contracts for configured-account/request validation,
  submission, result query/receipt, and supported cancellation. Use fakes in
  tests; no SDK installation, API call, or platform logic in widgets.
  - [x] **S6.3a Adapter values and protocol contracts.** Define secret-safe,
    Qt-free validation, submission, result-query, and cancellation interfaces.
  - [x] **S6.3b Deterministic fake adapter.** Add an injected, in-memory fake
    implementation for tests without platform SDKs or HTTP.
  - [x] **S6.3c Section checkpoint.** Review contracts and run focused/full
    verification.

  **Completed:** immutable adapter capability, request, validation, and receipt
  contracts plus a deterministic in-memory fake. The fake retains no credential
  material and implements no SDK, HTTP, or platform behaviour. Focused tests:
  8 passed. Full checkpoint: 754 passed, compilation and diff check passed.

- [x] **S6.4 Account connection controller** — composition-owned Qt-free
  controller/presentation state for configured-account availability, connect
  request, disconnect, validation, one friendly error, and disposal safety.
  No credential state, OAuth, or browser launch.
  - [x] **S6.4a Qt-free account availability, request, disconnect, and disposal
    controller.** Added injected secret-free boundaries and focused tests.
  - [x] **S6.4b Section checkpoint.** Run complete regression, compilation,
    generated-artifact cleanup, and tracker review.

  **Completed:** injected secret-free availability, connection-request,
  disconnect, platform validation, friendly-error, duplicate-request, and
  idempotent-disposal controller. Focused tests: 7 passed. Full checkpoint:
  761 passed, compilation and diff check passed.

- [x] **S6.5 Post composer** — Qt-free immutable draft controller for selected
  local video, caption, hashtags, platforms, per-platform validation, and
  save/cancel/reset. No upload, network call, caption generation, or duplicate
  widget state.
  - [x] **S6.5a Immutable local draft controller.** Added injected validation,
    save/cancel/reset, friendly-error, and disposal behavior with focused tests.
  - [x] **S6.5b Section checkpoint.** Complete focused/full verification and
    tracker review.

  **Completed:** immutable local draft composition with injected per-platform
  validation and save callback, safe cancel/reset, friendly errors, and
  disposal. Focused tests: 4 passed. Full checkpoint: 765 passed, compilation
  and diff check passed.

- [x] **S6.6 Scheduling model** — exact timezone-aware one-time and recurring
  daily publication scheduling, configurable default slots (09:00, 13:00,
  17:00, 19:00), enabled state, deterministic next run, and explicit DST
  handling. No worker sleep or publishing execution.
  - [x] **S6.6a Pure daily scheduling value.** Added immutable IANA-zone daily
    slots, deterministic injected-time next-run calculation, disabled state,
    and explicit DST ambiguity/nonexistence rejection.
  - [x] **S6.6b Restart-safe strict serialization and section checkpoint.**

  **Completed:** immutable daily schedule slots with strict primitive mapping,
  IANA-zone preservation, deterministic injected-time next run, disabled state,
  and explicit ambiguous/nonexistent DST-time rejection. Focused tests: 9
  passed. Full checkpoint: 774 passed, compilation and diff check passed.

- [x] **S6.7 Persistent publishing queue** — repository-backed queued,
  scheduled-waiting, processing, published, failed, and cancelled states with
  restart recovery, deterministic IDs, idempotence, cancellation, eligible
  retry, stale-callback/terminal protection, and transactional persistence.
  No platform call in repository tests.
  - [x] **S6.7a Persistent identity and strict transition foundation.** Added
    dedicated strict queue storage, idempotent enqueue, generation-based stale
    callback protection, retries, cancellation, and focused temporary-SQLite
    coverage.
  - [x] **S6.7b Recovery, rollback coverage, and section checkpoint.**

  **Completed:** dedicated strict SQLite queue identity with queued/waiting,
  processing, published, failed, and cancelled transitions; generation-based
  stale-callback rejection; idempotent enqueue/cancellation; eligible failed
  retry; strict safe errors; and deterministic restart reconstruction. Focused
  tests: 9 passed. Full checkpoint: 783 passed, compilation and diff check
  passed.

- [x] **S6.8 Safe mock publishing orchestration** — connect queue to injected
  fake adapters only; cover success, failure, cancellation, retry, shutdown,
  no orphan worker, no duplicate submission, and no post after cancellation.
  - [x] **S6.8a Retry eligibility and idempotency.** Retry accepts only the
    safe retryable failed categories, preserves the canonical queue item, and
    ignores repeated or non-failed requests. Focused orchestration tests: 6
    passed; compilation and diff check passed.
  - [x] **S6.8b Callback, concurrency, shutdown, restart, and checkpoint.**

  **Completed:** the Qt-free orchestrator acquires only due queued work through
  the persistent queue, validates through injected fake-only adapters, and
  applies safe terminal success/failure transitions. Callback handling is
  generation-gated and idempotent: duplicate, stale, wrong-attempt, and late
  callbacks cannot mutate a terminal or shutdown entry. Explicit bounded
  concurrency uses exact acquire/release accounting, including safe failure
  paths and no double release. Shutdown prevents new dispatch; a new
  orchestrator safely leaves persisted processing work for queue recovery
  rather than duplicating submission. Queue transition failures do not leak
  in-memory capacity, while the S6.7 repository transaction tests cover the
  persistent rollback boundary. Focused S6.8 tests: 13 passed; S6.7 tests: 9
  passed. Full checkpoint: 796 passed; compilation and diff check passed.

- [x] **S6.9 Composition and UI integration** — composition-owned Accounts,
  Post Composer, Schedule, and Publishing Queue bindings. Widgets use only
  immutable state and injected actions; no repository, credential, or adapter
  ownership and no native auth/upload dialogs in automated tests.

  **Completed:** the single application composition root optionally builds one
  publishing integration controller from the existing queue, orchestrator,
  Accounts controller, and Post Composer controller. The Qt-free controller
  owns command routing, refresh, safe action eligibility, cancellation, retry,
  friendly errors, and coordinated disposal; it does not own a repository,
  credential provider, or adapter. The thin Publishing Queue page renders only
  immutable item state and delegates refresh/publish/retry/cancel actions back
  to the injected controller. Publishing UI errors use stable friendly messages
  and never relay raw exception text. Focused S6.9 tests: 6 passed
  (`tests/test_stage6_publishing_integration.py -q`); S6.8: 13 passed; S6.7:
  9 passed. Full checkpoint: 802 passed; compilation and diff check passed.

- [x] **S6.10 Final integration and security audit** — focused/full tests,
  compilation, diff check, composed smoke tests, and audit for credentials,
  live networking/uploads/OAuth, `shell=True`, pickle, widget-owned
  persistence, duplicate dependencies, and Stage 7 scope.

  **Completed:** deterministic final coverage drives one publication through
  the composition root, persistent queue, injected fake credential provider,
  and injected fake adapter, then verifies shutdown. The Stage 6 source set was
  audited for TODO/FIXME markers and disallowed live-execution mechanisms
  (`shell=True`, pickle, browser, and common network clients). Queue storage,
  presentation state, and errors remain secret-safe; all user-facing publishing
  errors are fixed friendly text. Focused S6.10 tests: 2 passed
  (`tests/test_stage6_final_audit.py -q`); S6.9: 6 passed; S6.8: 13 passed;
  S6.7: 9 passed. Final checkpoint: 804 passed; compilation and diff check
  passed. **Stage 6 is complete. Next section: Stage 7 (not started).**

## S6.1 acceptance criteria

Every S6.1 model must be immutable, deterministic, explicitly validated,
Qt-free, network-free, and unable to carry raw credential/secret values. Tests
must use only values/fakes and never access a real account or platform.

## Last safe checkpoint

## Continuation checkpoint

- Completed through: **S6.3c — platform adapter contracts section checkpoint**.
- Latest full regression: **754 passed**; compilation and `git diff --check`
  passed.
- Exact next task: **S6.4 — Account connection controller**. Reuse the Qt-free
  immutable presentation-state and friendly-error conventions in
  `app/application`, with injected credential-boundary services only.

- Added immutable one-time `ScheduledPublication`, `PublicationAttempt`, and
  terminal `PublicationResult` values with strict IANA zone/timestamp parsing,
  DST ambiguity rejection, safe terminal error details, and exact mapping
  round trips. Recurrence and next-run calculation remain explicitly deferred
  to S6.6.
- Focused test: `python -m pytest tests/test_stage6_publishing_values.py -q`
  — 91 passed.
- S6.1 checkpoint: `python -m pytest -q` — 735 passed; full compilation
  passed.
- `git diff --check` passed.
- Exact next task: **S6.2a — credential reference and availability contracts.**
