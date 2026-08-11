# AI Media Studio 0.2.0 release notes

## Release status

Version 0.2.0 is an unsigned internal Windows one-folder release candidate.
Repository implementation and automated validation are complete; clean-machine
deployment acceptance is pending. Public release is not approved.

## Completed capabilities

- Local media library import, metadata probing, project/timeline editing,
  subtitles, audio planning, and render planning.
- Durable SQLite records for queues, schedules, retries, cancellation,
  diagnostics, backup/restore, and forward-only migrations.
- Qt desktop screens for the local workflow, Operations, Accounts, publishing
  preparation, queue state, and safe status messages.
- Windows Credential Manager-backed YouTube connect/reconnect that stores only
  opaque credential references in application data.
- Private YouTube pilot governance, audit/recovery evidence, emergency pause,
  and per-account activation policy.

## Supported platform boundary

The normal desktop application is offline. YouTube has one recorded private
pilot only; normal composition does not bind a live adapter. Facebook,
Instagram, and TikTok remote publishing remain disabled and unsupported.

## Security and data

Credentials are not stored in SQLite, configuration, logs, diagnostics,
backups, queue payloads, or presentation state. User data is stored beneath
`%LOCALAPPDATA%\ai-media-studio`; manual replacement or uninstall must
preserve it. Backups and diagnostics are local and redacted.

## Packaging and validation

The release archive, executable checksums, build environment, and local launch
evidence are in `docs/release-manifest.md`. Local verification completed with
894 passing tests, compilation, package-content validation, and diff checks.
The package is unsigned, has no installer, and has no automatic updater.

## Remaining deployment requirement

Run `docs/clean-machine-acceptance.md` on a separate clean Windows x86_64
machine before any internal or public distribution. That is a release
acceptance activity, not unfinished repository work.
