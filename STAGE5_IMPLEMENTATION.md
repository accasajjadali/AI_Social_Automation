# Stage 5 implementation checklist

Overall status: complete. Last full verification: 644 passed; compilation and `git diff --check` passed.

Current task: Stage 5 complete.
Next task: None. Stage 6 was not started.
Decision: editing times are stored as numerator/denominator integer pairs; core editing entities are never pickled or stored as opaque JSON. Project controllers are composition-owned and share one injected repository; widgets receive controllers/dialog factories/providers only. MainWindow receives the composition container, passes its exact shared controllers to ProjectsPage, and writes the opened project to the composition-owned ProjectSession before Editor navigation. Provider tests avoid native dialogs.

- [x] A. Application composition root and dependency ownership
- [x] B. Persistent projects, tracks, clips, and exact subtitle timing
- [x] C. Repository-backed Media Library UI
- [x] D. Background multi-file import workflow
- [x] E. Project management UI and CRUD
  - [x] E1. Qt-free project-list controller
  - [x] E2. Exact project creation controller
  - [x] E3. Injected create-project dialog
  - [x] E4. Selected-project open/rename/duplicate/delete actions
  - [x] E5. Projects page bindings
  - [x] E6a. Composition-owned project dependencies
  - [x] E6b. Shell injection, rename/confirmation bindings, real dependency graph, and full checkpoint (586 passed)
- [x] F. Persisted functional timeline editor
  - [x] F1. Qt-free immutable timeline state, selection, and exact rational playhead controller
  - [x] F2. MainWindow Editor page bound to the composition-owned current-project session
  - [x] F3. Qt-free exact track/clip commands, transactional save-before-session update, and bounded undo/redo history (590 passed)
  - [x] F4. Provider-backed supported editing commands, undo/redo, safe error presentation, and non-recursive Editor refresh (592 passed)
- [x] G. Selected-clip inspector and validation
  - [x] G1. Qt-free selected-clip inspector delegation for exact move/trim validation (focused tests passed)
  - [x] G2. Exact Inspector view model, composition-owned widget, persisted move/trim refresh, cancellation/failure safety, and GUI lifecycle checks (597 passed)
- [x] H. Subtitle panel and SRT workflows
  - [x] H1. Qt-free subtitle list state, deterministic repository cue IDs, and exact cue selection/navigation (focused tests passed)
  - [x] H2. Explicit replace-SRT import, atomic UTF-8 export, composition-owned panel, and guarded lifecycle refresh
  - [x] H3. Repository persistence-before-history subtitle undo/redo with exact snapshots and project/track isolation (605 passed)
- [x] I. Audio planning panel
  - [x] I1. Qt-free selected-clip audio-plan state with exact clip/fade timing and truthful empty states (focused tests passed)
  - [x] I2. Composition-owned Audio Panel presentation and guarded lifecycle refresh (608 passed)
  - [x] I3. Repository-persisted audio-plan update/undo/redo history with exact fades (609 passed)
- [x] J. Export UI and validated render-job creation
  - [x] J1. Qt-free export request validation and exact domain plan construction without rendering (focused tests passed)
  - [x] J2. Deterministic immutable queue-ready render-job creation after validated export planning (focused tests passed)
  - [x] J3. Idempotent injected queue submission with truthful queued state and no execution (613 passed)
- [x] K. Non-blocking render queue, cancellation, and retry
  - [x] K1. Injected render queue state machine with persisted queued/running/progress/terminal transitions and stale-callback protection (focused tests passed)
  - [x] K2. Injected worker lifecycle with matching cancellation, terminal cleanup, and terminal-state retry (focused tests passed)
  - [x] K3. Full queue state-machine checkpoint with persisted transitions, cancellation/retry, stale callback protection, and worker cleanup (615 passed)
- [x] L. Persistent validated application settings
  - [x] L1. Immutable portable application settings, explicit validation, deterministic defaults, strict JSON schema, and atomic local repository persistence
  - [x] L2. Qt-free persisted/draft presentation controller, one-shot injected chooser providers, save/cancel/reset behaviour, post-save propagators with rollback, and a composition-owned Settings page (20 focused tests; 635 full tests passed)
- [x] M. Truthful dashboard integration
  - [x] M1. Immutable repository-backed dashboard summaries, truthful empty/failure states, deterministic counts, and disposal-safe refresh subscriptions
  - [x] M2. Composition-owned queue-refresh subscription plus MainWindow project/media/dashboard refresh bindings (5 focused tests; 639 full tests passed)
- [x] N. Error handling and clean worker shutdown
  - [x] N1. Friendly error reporter, idempotent shutdown state, queue admission closure, and render-worker cancellation
  - [x] N2. Cooperative import-presenter disposal, stale-callback suppression, MainWindow close binding, and generic cancellable/disposable shutdown support (7 focused tests; 643 full tests passed)
- [x] O. Focused tests, GUI smoke test, full regression, and checklist audit
  - [x] O1. Final source audit: no Stage 5 fake production data, pickle, unsafe shell invocation, widget-owned persistence, or canonical float editing timing found; existing platform abstraction stubs remain outside Stage 5 scope
  - [x] O2. Deterministic composed MainWindow smoke test, focused final checks, 644 collected/passing tests, compilation, `git diff --check`, and generated-bytecode restoration

Items are checked only after their working implementation and tests pass.
