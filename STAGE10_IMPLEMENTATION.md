# Stage 10 — AI Metadata Manager

## Status and scope

**Complete at the repository level.** Stage 10 adds local, provider-neutral metadata assistance without activating remote AI or social publishing.

S10-01 through S10-09 deliver: one Stage 9 `AiEngine` boundary; validated workspace-scoped Channel Profiles; additive schema-v2 SQLite persistence; typed metadata requests/results and deterministic platform rules; a provider-neutral prompt/service; deterministic offline Mock output; Channel Profiles and AI Metadata Studio pages; and composition/navigation/lifecycle integration.

## Architecture and dependency flow

`Desktop bootstrap → ChannelProfileRepository → ChannelProfileService → Channel Profiles page` is the profile-management path. The same repository is injected into `MetadataGenerationService` with the already-composed `AiEngine`. `MetadataStudioPage` receives that metadata service and profile service; it neither creates sessions/repositories nor imports concrete providers.

`MetadataRequest` validates the request before execution. The service loads the workspace-scoped profile, creates a deterministic prompt, calls only `AiEngine.generate("metadata", ..., require_json=True)`, then parses a `MetadataResult`. Provider failures and malformed output become generic actionable errors rather than raw output.

## Domain, persistence, and validation

Channel Profile Pydantic models validate IDs, text, lists, ranges, timestamps, unique items, and required/forbidden phrase conflicts. They contain identity, platform, audience, region, language, niche, voice/tone, CTA, content preferences, and metadata defaults—not credentials.

Schema version 2 adds the `channel_profiles` table, workspace/name uniqueness, indexes, and a migration-ledger entry. It is additive for new databases, compatible version-1 databases, and repeated startup. The repository supports create/read/update/list/import/duplicate/delete/default selection. Profile imports validate before write, profile duplication reconstructs through domain validation, and corrupt JSON fails closed without exposing unsafe content or destroying other records.

Typed metadata models support titles, descriptions, captions, hashtags, keywords, search tags, calls to action, thumbnail text, and pinned comments. They require a topic or source, selected outputs/platforms, unique selections, and valid counts. Deterministic local platform rules cover YouTube, YouTube Shorts, Facebook, Instagram, TikTok, LinkedIn, X/Twitter, and Generic.

## Desktop behavior

Channel Profiles and AI Metadata Studio appear once in the existing main-window navigation. The Studio maps visible inputs to the typed request, runs generation through a Qt worker, guards duplicate active generation, supports cancellation by ignoring late completion, preserves inputs/manual edits on failure, and offers editable outputs plus deterministic copy-field, copy-all, and clear actions. Default profile state is persisted in the repository and restored after restart; no profile data is placed in desktop settings.

## Security audit

- Metadata generation flows only through the injected Stage 9 `AiEngine`.
- No Stage 10 module imports a vendor SDK, makes an HTTP call, creates a provider registry, or creates a second engine.
- Channel Profiles and metadata persistence contain no API keys, tokens, credentials, or remote account material.
- Existing Google imports are confined to the pre-existing YouTube reconnect flow, outside Stage 10 metadata.
- No prompts, history, raw responses, unsafe warnings, tracebacks, or secrets are persisted by this feature.
- Normal desktop publishing and remote dispatch remain disabled by default and unchanged.

## Material modules

`app/application/channel_profiles.py`, `channel_profiles_controller.py`, `metadata_models.py`, `platform_rules.py`, `metadata_service.py`, `ai_engine.py`, `composition.py`, `desktop_bootstrap.py`, and `services.py`; `app/repositories/channel_profiles.py`; database models/migrations/session setup; and GUI pages/navigation in `app/gui/` are the Stage 10 implementation surface.

## Testing and final verification

Focused coverage protects profile validation/CRUD/corruption/migration/defaults, metadata contracts/platform rules, prompt/service behavior, Mock determinism, GUI editing/copy/clear/failure/cancellation, and desktop composition/navigation/restart/shutdown. S10-10 runs the complete suite, compilation, and diff validation.

Final S10-10 verification: `python -m pytest` — **943 passed**;
`python -m compileall app tests` — passed; `git diff --check` — passed.
Migration coverage includes new schema creation, a version-1 upgrade, and
repeated idempotent startup. Desktop bootstrap coverage verifies clean startup
and shutdown without leaving a GUI process running.

## Known limitations and explicit deferrals

There is no remote AI transport, API-key editing, hosted provider credential onboarding, streaming, image generation, prompt/history persistence, or provider-network behavior. The local Mock is suitable for offline workflow/testing, not production creative quality. Social publishing behavior is not changed. A later approved stage may add remote transport only through the existing single `AiEngine`, opaque Windows Credential Manager references, explicit consent, limits, redaction, and opt-in user controls.
