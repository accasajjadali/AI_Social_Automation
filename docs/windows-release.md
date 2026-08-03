# Windows distribution and release policy

The supported distribution is a **PyInstaller one-folder x86_64 build**, **not an installer**.
It is appropriate for internal/offline testing only until a signing
certificate and installer ownership are approved. Normal desktop launch is
`ai-media-studio.exe` with no console window. Automatic updates are not
implemented; updates are manual replacements of the application folder.

## Reproducible build

Use Windows x86_64, Python 3.11–3.14, and the project virtual environment.
Install the optional `build` dependency group in a controlled build environment,
then run:

```powershell
./scripts/build_windows.ps1 -Release
```

The output is `build/windows/release/AI Media Studio/ai-media-studio.exe`.
`-Release` only changes the output location; it does not sign the executable.
The build configuration excludes tests, caches, source-only artifacts,
databases, logs, backups, media, credentials, and local settings. Do not run a
build from a dirty release workspace without inspecting the output contents.

## Runtime paths and lifecycle

Read-only code/resources resolve beside the frozen executable. Writable user
data is under `%LOCALAPPDATA%\ai-media-studio`: `data`, `logs`, `backups`, and
`desktop-settings.json`. The installation directory is read-only; uninstall or
manual replacement must not delete user data. Paths with spaces and Unicode are
supported. First launch remains offline, validates runtime before Qt, migrates
only the user database, and starts publishing disabled.

## Trust and acceptance

No signing key or certificate is included. Unsigned internal builds can trigger
Windows SmartScreen and must not be described as signed/public releases. A
public release needs an external code-signing certificate, a verified signing
step, checksum/release ownership, clean-machine install/upgrade testing, and a
manual acceptance checklist covering workspace recovery, queues/schedules,
backup/restore, unavailable secret storage, and clean shutdown.

## Current handoff status

Stage 8 repository implementation and validation are complete. Distribution is
**RELEASE PENDING** until the clean-machine checklist is executed on a separate
Windows installation. No public or signed release is approved, no installer is
implemented, and remote publishing remains disabled by default.
