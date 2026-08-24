# AI Media Studio / Social Media Automation Platform

## Folder-to-Publish 0.3.0 status

The multi-account local Folder-to-Publish pipeline is offline-ready: explicit
folder/account mappings, scan and media eligibility, transcript and detector
boundaries, clip/edit/render/subtitle lineage, editable metadata, local schedule
planning, fail-closed platform adapters, and duplicate-safe dispatch recovery are
implemented. The deterministic release fixture uses no network access.

Guarded official transports and desktop OAuth onboarding now exist for
YouTube, Meta, and TikTok. Connecting an account never enables publishing:
exact-account checks, local review, explicit confirmation, platform approval,
and privacy gates still apply. Without approved platform credentials and
explicit activation, these integrations are not available for real publishing.
Local schedules require the desktop to remain running. See
[social platform setup](docs/social-platform-setup.md),
[operator handoff](docs/folder-to-publish-operator-handoff.md), and the
[release manifest](docs/folder-to-publish-release-manifest.json).


This is a Windows-focused, local desktop application and local CLI for media
library management, video editing, local publishing preparation, and durable
queue records. It is not a cloud service and does not expose an HTTP API.

## Supported runtime

- Windows 10 or Windows 11, 64-bit.
- CPython 3.11 through 3.14. The desktop launcher checks this range before Qt
  starts; unsupported runtimes exit with an actionable message.
- A virtual environment is recommended. The verified development environment is
  `.venv\\Scripts\\python.exe` on Windows.
- PySide6 is required for the desktop UI. FFmpeg/FFprobe are optional until a
  workflow that needs them is selected; configure their paths in Settings.

Install development dependencies from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Run tests and compilation checks:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app tests
```

Run the local CLI:

```powershell
.\.venv\Scripts\social-media-platform.exe setup-admin
.\.venv\Scripts\social-media-platform.exe login
```

The desktop entry point is `app.gui.application:run`. It uses the local desktop
composition and starts with remote publishing disabled. A PyInstaller
one-folder executable has been built and launched locally, but it has not
passed an interactive clean-machine launch/restart acceptance. No installer or
signing artifact exists. See
[Windows setup](docs/windows-setup.md) and
[release governance](docs/release-governance.md).

## What works locally

| Area | Current status |
| --- | --- |
| Media library, import, project/timeline editing, subtitles, audio planning, and render planning | Local desktop functionality with repository-backed state. |
| SQLite queue, retry state, cancellation, and recovery records | Local durable functionality. |
| Publishing domain, account presentation, draft composition, schedules, and publishing queue UI | Local/offline by default. Controlled activation is fail-closed and does not bind a transport in normal desktop composition. |
| YouTube legacy upload service | Source and mocked tests exist; it requires separately configured Google credentials and is not wired into the Stage 6 desktop composition. |
| Facebook and Instagram publishing | Exact-account Meta onboarding and guarded Graph transports are wired; real use requires the configured developer app, permissions, and explicit queued upload. |
| TikTok publishing | Desktop OAuth, creator checks, consent gates, compliant file upload, and status polling are wired; unaudited clients remain private-only. |
| Controlled YouTube private pilot | One manually authorized private pilot completed with safe local evidence. General desktop publishing remains disabled. |
| OAuth onboarding from the desktop | Explicit YouTube, Meta, and TikTok reconnect stores credentials through Windows Credential Manager; it does not enable publishing. |
| AI Metadata Studio | Offline deterministic Mock generation, Channel Profiles, platform guidance, and editable local results. Hosted AI providers remain disabled placeholders. |
| Installer, automatic updates, cloud sync, analytics, hosted AI generation | Not supported. |

No command, test, or normal desktop startup should make a network request,
launch a browser, upload media, or publish to an account without future,
explicitly approved production integration work.

## AI Metadata Studio

Stage 10 adds Channel Profiles and AI Metadata Studio to the desktop navigation.
Profiles are workspace-local validated writing preferences; they never contain
API keys, tokens, credentials, or remote account data. The Studio uses the
existing injected `AiEngine` and deterministic offline Mock provider to create
editable titles, descriptions, captions, hashtags, keywords, search tags,
calls to action, thumbnail text, and pinned comments. It neither enables a
hosted provider nor changes publishing policy. See
[Stage 10 implementation](STAGE10_IMPLEMENTATION.md).

## Configuration and local data

`app/config/default.yaml` is the checked-in default configuration. It defines
the SQLite path, content/workspace roots, queue/scheduler settings, supported
video extensions, and optional YouTube settings. The application currently does
not document or consume environment-variable overrides.

For a repository-root install, local paths default to:

- Database: `data/social_automation.db`
- Local CLI session: `data/local-session.json`
- Credential key path: `data/secrets/credential.key`
- Content root: `content/`
- Workspace storage: `content/workspaces/`
- Log directory: `logs/`

These files are local operational data. Do not commit database files, media,
session files, credential keys, credentials, logs, or `.venv` content. Current
Stage 7 provides local, secret-free backup/restore, diagnostics, migration, and
rotating-log services. The desktop Operations page presents local health,
diagnostics export, backup, and confirmation-gated restore; use the documented
procedure in `docs/operations.md`, handle all local data as sensitive, and
never copy an active database outside that procedure.

## Security boundaries

Widgets receive injected controllers and immutable presentation state; they do
not own repositories, platform adapters, or credential providers. Stage 6
publishing adapters are deterministic fakes. Credential material must never be
placed in UI state, queue payloads, logs, manifests, audit details, or tests.

Desktop YouTube connect/reconnect uses Windows Credential Manager and keeps
only opaque references in local SQLite data. Legacy encrypted records remain
opaque and are never exported or silently migrated. Never place OAuth client
secrets, access tokens, refresh tokens, or API keys in the repository, YAML
configuration, documentation, or command history.

## More documentation

- [Architecture](docs/architecture.md)
- [Windows setup and operations](docs/windows-setup.md)
- [Platform support matrix](docs/platform-support.md)
- [Social platform setup](docs/social-platform-setup.md)
- [Release governance](docs/release-governance.md)
- [Windows build evidence](docs/windows-build-evidence.md)
- [Stage 8 release handoff](docs/release-manifest.md)
- [Version 0.2.0 release notes](RELEASE_NOTES_v0.2.0.md)
- [Final project status](FINAL_PROJECT_STATUS.md)
- [Folder-to-Publish operator handoff](docs/folder-to-publish-operator-handoff.md)
- [Folder-to-Publish release manifest](docs/folder-to-publish-release-manifest.json)
