# Release acceptance checklist

Before an internal Windows build is distributed, record the application version,
Python and PyInstaller versions, architecture, exact build command, artifact
path/size/checksum, and whether the executable was actually launched. Verify a
clean per-user startup, existing-user restart, user-data paths, migrations,
queues/schedules, backup/restore, diagnostics, unavailable secret storage,
offline-disabled publishing, no first-launch network call, and clean shutdown.

Inspect the one-folder output for accidental databases, media, logs, backups,
settings, credentials, tests, cache files, source worktrees, and signing keys.
Record signing and installer status truthfully. This repository currently
produces no installer, performs no signing, and has no automatic update path.
Public release requires an external certificate, installer decision, checksum
and release ownership, and a manual clean-machine acceptance result.

## Current handoff status

Repository implementation and repository validation are **COMPLETE**. External
deployment validation is **RELEASE PENDING** because no separate clean Windows
computer, VM, or Windows Sandbox is currently available. This checklist remains
required before internal or public distribution. Public and signed releases are
not approved; no installer or automatic updater is implemented; remote
publishing remains disabled by default. Stage 9 is not started.
