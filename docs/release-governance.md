# Release and publishing governance

## Supported release states

| State | Allowed claim | Approval authority | Required evidence |
| --- | --- | --- | --- |
| Internal offline build | Local media, editing, local queue/schedule planning, diagnostics, and backup/restore only. | Release owner | Full automated verification, local launch evidence, and release checklist. |
| Controlled YouTube pilot | One approved private-by-default YouTube test-account workflow only. | Release, security, credential-store, platform, and test-account owners. | All internal evidence plus approved secret storage, Google approval/configuration, a controlled account, and manual pilot record. |
| Release candidate | The exact internally verified feature set, never a public live-platform claim by default. | Release and support owners | Clean-machine package/upgrade evidence, artifact hash, limitations, rollback, and support record. |
| Public release | Only a separately approved, signed, support-owned distribution. | Product/release, security, legal/platform, and support owners. | All release-candidate evidence plus signing, distribution, privacy, and support approval. |

The normal desktop composition is offline: it provides no configured platform
adapter and no remote dispatch. Explicit YouTube credential onboarding uses
Windows Credential Manager only, and a completed approval record still does
not itself enable publishing. One separately authorized private YouTube pilot
has safe local evidence; it did not change the normal offline default.

## Publishing activation policy

Remote publishing is disabled by default in every configuration and build.
`ReleaseGovernancePolicy` is a pure, secret-free gate that can say whether a
future controlled YouTube pilot may be configured; it never activates remote
dispatch. The current desktop bootstrap remains disabled even for a complete
policy record.

Before a later implementation may enable a pilot, all of these are required:

1. controlled-pilot release channel;
2. YouTube-only platform selection;
3. named release, rollback, and incident owners;
4. release, security, approved secret-store, platform, and test-account
   approval;
5. an explicit per-account readiness check;
6. a clear first-real-publish confirmation by the user;
7. private visibility by default (unlisted only when explicitly approved);
8. a safe local audit record containing identifiers and fixed outcome codes,
   never credentials, content bytes, raw responses, or exception text; and
9. an emergency kill switch that prevents new dispatch and leaves local queue
   work recoverable.

Tests, debug builds, and internal builds use fake/injected adapters only. They
must not call OAuth, open a browser, issue an HTTP request, upload media, or
publish remotely. Facebook, Instagram, and TikTok are not pilot platforms in
this stage.

## Credential and account governance

An approved Windows OS-backed secret store is required before desktop account
onboarding can be enabled. There is no plaintext, YAML, SQLite, environment,
clipboard, log, diagnostic, backup, or build-artifact fallback. OAuth scopes
must be minimal, test accounts must be separate from production accounts, and
platform consent/redirect URI/ownership requirements must be approved before
use.

The credential lifecycle owner approves connection, rotation, revocation, and
reconnect procedures. Disconnect clears only the approved local reference and
must not claim remote revocation or deletion without confirmed platform
evidence. Existing legacy encrypted records require backup and a
user-directed reconnect plan; they are never silently exported or downgraded.

## Data, security, and operations governance

Users own their local media, projects, settings, queues, schedules, logs, and
backups. The application must not silently delete user data on uninstall,
manual replacement, failure recovery, or migration. Backup and restore are the
user's responsibility under the documented local procedure; secret references
in a restored database require reconnect and do not restore secret material.
Media retention follows user-managed storage policy. Diagnostics and rotating
logs follow the bounded retention documented in `operations.md` and remain
redacted.

The trusted boundary is the local application composition plus an approved
injected secret/adapter boundary. Media files, platform responses, filesystem
errors, network errors, logs, diagnostic inputs, and configuration files are
untrusted. Redaction is mandatory before any presentation, diagnostic, log,
backup, or persistence boundary. Raw exceptions, tracebacks, credential
values, OAuth data, cookies, authorization headers, and signing material are
prohibited recovery paths.

Security incidents are owned by the incident owner: disable remote dispatch,
preserve safe local evidence, rotate/revoke through the approved platform and
secret-store procedure, notify the release owner, and do not attempt an
unreviewed credential export. Vulnerability/dependency reviews occur before a
release candidate; external binaries (Python, PySide, FFmpeg/FFprobe,
PyInstaller, and later SDKs) require version, source, checksum/signature where
available, and compatibility review. Public distribution requires code signing;
no repository workflow creates or stores signing keys.

## Release, migration, support, and rollback ownership

The release owner owns release status, version/release notes, artifact checksum,
and known-limitations statement. The rollback owner owns manual replacement and
database recovery guidance. The incident owner owns the safe disablement and
escalation process. A support owner must be named before any release candidate
or public distribution.

Supported target architecture is Windows x86_64. Compatibility changes must be
forward-only and preserve user data; migrations do not downgrade or reset a
newer database. A failed migration, restore, or upgrade keeps the previous
database available for recovery. Every release decision retains its checklist,
tool versions, automated test result, clean-machine result, artifact hash,
signing status, and limitation record.

See `windows-release.md`, `release-acceptance.md`, `operations.md`,
`credential-storage.md`, and `platform-support.md` for the applicable
procedure and current limitations.
