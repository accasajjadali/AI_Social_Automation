# Windows setup and local operations

## Prerequisites

Use 64-bit Windows 10 or 11 and CPython 3.11–3.14. Install the project in a
user-writable directory. A current verified development setup uses:

```powershell
cd D:\AI_Social_Automation
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

PySide6 is required for desktop UI modules. FFmpeg and FFprobe are optional
local executables; configure their paths in the application's Settings page
when a local render/probe workflow needs them. They are never downloaded or run
automatically by setup instructions.

## Local startup and validation

Use the CLI for established account/workspace setup:

```powershell
.\.venv\Scripts\social-media-platform.exe setup-admin
.\.venv\Scripts\social-media-platform.exe login
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app tests
```

The desktop entry module is `app.gui.application`. It validates the documented
Python range before creating a Qt application and uses the local desktop
bootstrap. Remote publishing remains disabled by default. A PyInstaller
one-folder build definition exists, but no installer, update mechanism, signed
artifact, or clean-machine acceptance build has been produced.

## Configuration and data

The checked-in default is `app/config/default.yaml`; do not add secrets to it.
There are no supported environment-variable overrides at this time. Paths are
resolved relative to the repository root for this development setup.

| Data | Default path |
| --- | --- |
| SQLite database | `data/social_automation.db` |
| Local session | `data/local-session.json` |
| Credential key | `data/secrets/credential.key` |
| Content/workspaces | `content/` and `content/workspaces/` |
| Logs | `logs/` |

The desktop runtime uses per-user runtime paths for logs, backups, and desktop
settings when frozen. Local rotating diagnostics and staged secret-free
backup/restore services are available; see `operations.md`. Do not copy an
active database while the application is running, and never share session or
credential material in support requests.

## Operational limitations

- No Windows installer or updater exists.
- OAuth/browser flows start only after an explicit Accounts-screen connect action.
- Real platform transports remain guarded by exact-account credentials, platform
  approvals, local review, and explicit publishing confirmations. See
  `social-platform-setup.md`.
- Automated tests use temporary data, fakes, and mocked clients; they do not
  upload or publish.
- Release state, remote-publishing activation, credential, and incident rules
  are defined in `release-governance.md`.
