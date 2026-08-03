# Clean-machine acceptance checklist

Use the SHA-256 values in `release-manifest.md` before extracting the approved
one-folder ZIP on a clean Windows 10/11 x86_64 machine with a non-administrator
test user. Extract outside the repository and `%LOCALAPPDATA%`.

1. Verify the ZIP hash, extract it, and verify `ai-media-studio.exe` hash.
2. Launch the executable; confirm a visible no-console window, offline status,
   and no browser, OAuth, network, upload, or publishing action.
3. Confirm `%LOCALAPPDATA%\ai-media-studio` receives user data only and the
   installation folder has no runtime writes.
4. Close, relaunch, and confirm workspace, migration, queue/schedule state,
   diagnostics export, backup/restore confirmation, unavailable credential
   behavior, and clean shutdown.
5. Record Windows version, SmartScreen/signing observation, file/hash result,
   launch/restart outcome, upgrade/manual-replacement outcome, and any failure.
6. Sajjad Ali must record the go/no-go decision. Installer and signing remain
   separate decisions; do not claim either without external evidence.
