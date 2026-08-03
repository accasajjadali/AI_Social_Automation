# Changelog

## 0.2.0 — 2026-08-01

### Added

- Windows desktop composition for local media, editing, operations, publishing
  preparation, durable queue/scheduling state, and recovery workflows.
- SQLite migrations, backups, diagnostics, redaction, and per-user runtime
  paths.
- Secret-safe account onboarding through Windows Credential Manager, governed
  publishing preflight, private-pilot evidence, activation controls, and a
  fail-closed remote-dispatch policy.
- PyInstaller one-folder x86_64 build configuration, integrity evidence, and a
  clean-machine transfer checklist.

### Security

- Credentials remain outside SQLite, configuration, diagnostics, backups,
  logs, queue payloads, and UI state.
- General remote publishing remains disabled by default. Only one controlled,
  separately authorized private YouTube pilot has been observed.

### Release boundary

Repository implementation and validation are complete. Clean-machine Windows
deployment acceptance remains required before distribution. No installer,
automatic updater, signing, or public-release approval exists.
