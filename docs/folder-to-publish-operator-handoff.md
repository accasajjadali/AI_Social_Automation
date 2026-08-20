# Folder-to-Publish Operator Handoff

## What is ready

The desktop can keep each source folder tied to an explicit social account,
scan supported videos, preserve source files, create derived edit/render
lineage, prepare subtitles and editable metadata, plan account-specific local
slots, and record dispatch/recovery state. The deterministic release acceptance
uses two folders and two accounts and performs no network request.

## What remains externally gated

Official YouTube, Meta, and TikTok transports are present, but they remain
fail-closed without exact-account OAuth, appropriate developer permissions, and
the application's explicit approval gates. TikTok public posting is blocked
until TikTok approves the Content Posting audit; unaudited posting is
`SELF_ONLY`. Meta accounts outside app roles require Meta App Review and app
publication.

Local schedules require this desktop application to be running. YouTube native
`publishAt` scheduling is available only after the verified private pilot and
a separate mapping-level public-publishing confirmation. Meta/TikTok scheduling
must not be described as laptop-off native scheduling.

## Safe first-use checklist

1. Back up local application data using the Operations page.
2. Configure FFmpeg and FFprobe, then verify both tools in Settings.
3. Create each account and Channel Profile without entering secrets in profile
   text or folder configuration.
4. Create one explicit folder-to-account mapping per intended route.
5. Scan and review the mapping. Confirm that the displayed destination is the
   exact account intended for that folder.
6. Process a harmless licensed test video locally and review the derivative,
   subtitles, metadata, and planned time.
7. Enable only the exact platform/mapping mode that has passed its external
   gates and controlled pilot.
8. Verify the first remote result before expanding the batch.

## Recovery

- **Duplicate blocked:** open Dispatch Status and Recovery and inspect the
  existing matching attempt. Do not create another attempt merely because the
  button was clicked twice.
- **Ambiguous:** inspect the exact destination account on the platform. Automatic
  retry is intentionally blocked because the first request may have succeeded.
- **Failed or cancelled:** a new attempt is allowed only after explicit operator
  confirmation and must receive a new remote-attempt identity.
- **Database or journal concern:** stop dispatch work, use the documented backup
  and diagnostics procedures, and preserve the original files for review.
- **Kill switch:** deactivate the exact account/platform activation. Startup and
  reconnect remain fail-closed.

## Release verification

Run from a clean Windows checkout:

```powershell
python -m pip install -e ".[dev]"
python -m pytest tests/test_folder_to_publish_release.py -q
python -m pytest -q
python -m compileall app tests
python -m pip wheel . --no-deps -w dist-test
git diff --check
```

No test is permitted to invoke a real platform transport.
