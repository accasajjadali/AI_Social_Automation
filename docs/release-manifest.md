# Stage 8 release handoff manifest

## Status

This is an **unsigned internal Windows desktop release candidate**, not a
public release. It is suitable for further controlled acceptance only. The
normal desktop composition remains offline and remote publishing is disabled.

## Final Stage 8 status

| Area | Status |
| --- | --- |
| Repository implementation | **COMPLETE** |
| Repository validation | **COMPLETE** |
| External deployment validation | **RELEASE PENDING** — a separate clean Windows machine is unavailable |
| Public release | **NOT APPROVED** |
| Signed release | **NOT APPROVED** |
| Installer | **NOT IMPLEMENTED** |
| Remote publishing default | **DISABLED** |

The pending clean-machine checklist is a deployment acceptance activity, not
unfinished repository implementation. Stage 9 is not started.

## Verified local evidence

- Application version: `0.2.0`.
- Source baseline: `a0b49cc`; Stage 6--8 work is currently an uncommitted,
  verified working-tree handoff and must be committed/reviewed before release.
- Windows build: a PyInstaller one-folder x86_64 executable was built locally.
- Transfer archive: `AI-Media-Studio-0.2.0-win-x86_64.zip`.
- Executable SHA-256: `78D9544865AA8ABC92928465BFB1D17C5CA5799240135E56A91EF2BF07DAF907`
  (`11,337,135` bytes).
- Archive SHA-256: `8237A9ADE47E3C367D7124729BFAC56A02C79CAE80F5D33B18E0946BAB88503E`
  (`79,560,466` bytes).
- Build environment: CPython `3.14.6`, PyInstaller `6.21.0`, Windows 11
  `10.0.26200` x86_64.
- Interactive executable launch/restart: verified locally after the frozen
  resource-path fix; release and debug package windows appeared and controlled
  closes returned exit code 0. Clean-machine validation remains pending.
- Automated verification: offline deterministic tests, compilation, packaging
  configuration inspection, and diff validation are recorded in
  `STAGE8_IMPLEMENTATION.md`.
- Controlled YouTube evidence: one authorized private pilot completed for the
  approved test channel. Its safe remote ID and audit/recovery evidence remain
  local; this is not general publishing enablement.
- Final repository verification timestamp: `2026-08-01T07:10:15Z`.

## Release boundaries

- Supported distribution: Windows 10/11 x86_64 PyInstaller one-folder build.
- Installer: not built. Automatic updates: not implemented. Signing: not performed;
  no signing material is stored here.
- Runtime: CPython 3.11--3.14 with the packaged PySide6 runtime.
- User data: `%LOCALAPPDATA%\\ai-media-studio` holds data, logs, backups, and
  local settings. Manual replacement/uninstall must preserve this folder.
- Credentials: Windows Credential Manager is the sole approved desktop secret
  store. SQLite and backups retain opaque references only.
- Remote publishing: disabled by default. A controlled YouTube action needs a
  valid local credential reference, approved account/channel, governance,
  transport readiness, explicit per-account activation, private-only policy,
  expiry, and a user action. Facebook, Instagram, and TikTok remain disabled.
- Release owner: Sajjad Ali. Support owner: Sajjad Ali.

## Recovery and support

Use the Operations page to export sanitized diagnostics and create a validated
backup. Restore requires confirmation, preserves the active database on
failure, and requires restart/reconnect for opaque credential references.
For a suspected publishing/security incident, use the emergency local disable,
preserve safe evidence, and escalate to the designated release, rollback, and
incident owners. No remote deletion or credential export is a recovery step.

## External release gates

Before a distributable release, a named release/support owner must record an
go/no-go decision, complete clean-machine launch and restart/upgrade
acceptance, decide installer ownership, and obtain a signing certificate plus
an approved signing step if public distribution is intended. The current
transfer hashes and local build evidence are recorded above; clean-machine and
distribution approvals are pending. See
[`clean-machine-acceptance.md`](clean-machine-acceptance.md). No unsupported
signed, installed, or public release claim is made by this manifest.
