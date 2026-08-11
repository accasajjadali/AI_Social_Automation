# Windows build evidence — local S8.3 validation

## Reproducible local toolchain

- Python: CPython 3.14.6 x86_64
- PyInstaller: 6.21.0 (project optional dependency range `>=6.10,<7`)
- Platform: Windows 11 x86_64
- Distribution: unsigned PyInstaller one-folder internal build
- Installer: not built; not in scope
- Signing: not performed; no signing material is in this repository

The existing build script is the supported command when Windows execution
policy permits it:

```powershell
./scripts/build_windows.ps1 -Release
```

For the local evidence run, script execution policy blocked the `.ps1` file.
The equivalent documented PyInstaller invocation was run from the existing
virtual environment after installing only the optional build dependency:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean `
  --distpath build\windows\release --workpath build\pyinstaller-work `
  packaging\ai_media_studio.spec
```

The generated artifact is `build/windows/release/AI Media Studio/` with
`ai-media-studio.exe`. The local evidence artifact contained 1,425 files and
248,664,343 bytes. It includes `Qt6Core.dll`, the no-console executable, and
the packaged application resources. It contains no SQLite database, user
settings, logs, backups, imported/rendered media, test tree, cache, or bytecode
file. Google API discovery schemas are transitively packaged through the
legacy local dependency graph; they are API metadata, not OAuth client secrets,
credentials, tokens, or account data. They remain a release-size review item.

## Local launch and clean-machine status

An isolated `%LOCALAPPDATA%` smoke profile was prepared with one local
workspace. It verified creation of the documented `ai-media-studio` user-data
root and no database written below the installation folder. An initial
managed-context launch exited with code 1 before a window was visible. The
cause was repository-resolvable: the one-folder build collects `default.yaml`
under `_internal`, while frozen startup searched beside the executable. Frozen
resource lookup now uses the PyInstaller bundle root, and first launch creates
a local non-publishing workspace rather than requiring a CLI-created workspace.

After that correction, both release and debug one-folder builds were rebuilt.
Controlled release launches showed a visible `AI Media Studio` window, created
`%LOCALAPPDATA%\ai-media-studio\data\social_automation.db` plus the local log
directory, and closed with exit code 0. A second release launch also showed the
window and closed with exit code 0. A before/after snapshot found no runtime
writes under the installation folder. The package contains the bundled YAML
and `qwindows.dll`; no recent Windows Application error event was recorded.
This is local launch evidence, not clean-machine acceptance.

## Clean-machine transfer package

- Archive: `AI-Media-Studio-0.2.0-win-x86_64.zip`
- Archive SHA-256:
  `8237A9ADE47E3C367D7124729BFAC56A02C79CAE80F5D33B18E0946BAB88503E`
- Archive size: `79,560,466` bytes
- Executable SHA-256:
  `78D9544865AA8ABC92928465BFB1D17C5CA5799240135E56A91EF2BF07DAF907`
- Executable size: `11,337,135` bytes

Archive inspection found 1,436 entries, all required executable/configuration/
Qt resources, and no databases, credentials, logs, backups, diagnostics, user
settings, media, tests, caches, bytecode, or repository metadata.

Clean interactive Windows validation remains required before distribution:

1. Use Windows 10 or 11 x86_64 with a non-administrator test user.
2. Extract the one-folder artifact outside the repository and outside the user
   data root.
3. Launch from that folder, confirm a no-console desktop window, then close and
   relaunch it.
4. Confirm `%LOCALAPPDATA%\ai-media-studio` receives data/log/backup/settings
   writes and the installation folder remains read-only.
5. Exercise offline startup, workspace selection, migration, queue/schedule
   persistence, diagnostics export, secret-free backup, confirmation-gated
   restore, unavailable credential state, and clean shutdown.
6. Record Windows version, artifact hash, file count/size, warnings, launch and
   restart result, and any SmartScreen/signing observation. Do not claim a
   signing result without an actual approved signing step.

Remote publishing was disabled throughout this build and smoke preparation. No
network request, OAuth flow, real credential, upload, or publishing action was
used.

## Handoff status

Stage 8 repository implementation and validation are **COMPLETE**. The listed
clean-machine checks are **RELEASE PENDING** because no separate Windows
computer, VM, or Windows Sandbox is available. Public release and signing are
not approved; an installer is not implemented; remote publishing remains
disabled by default. This is an external deployment acceptance item, not
unfinished repository work.
