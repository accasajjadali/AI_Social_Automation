# Platform support matrix

| Platform or capability | Repository state | Supported end-user claim |
| --- | --- | --- |
| Stage 6 generic publishing adapters | Deterministic in-memory fake adapters | Offline testing and local UI state only. |
| YouTube legacy service | Google-client code plus mocked tests | Requires separate Google OAuth/client configuration; not wired to the desktop publishing flow. |
| Controlled YouTube private pilot | A single manually authorized private pilot has safe local evidence; tests use injected fake transport | General publishing is disabled. Normal desktop composition has no active remote adapter; a new action requires explicit governed activation. |
| Facebook Page video | Local persistence/service with an unconfigured Graph boundary | Not available for real publishing. |
| Instagram Reels | Local persistence/service with an unconfigured Graph boundary | Not available for real publishing. |
| TikTok | Local persistence/worker with an unimplemented transport boundary | Not available for real publishing. |
| Scheduler records | Durable local schedule/queue models with fail-closed activation gate | Local planning/state by default. Remote dispatch remains disabled unless a governed per-account YouTube pilot is explicitly activated. |

Any real integration requires platform approval, developer credentials, scopes,
quota/terms review, and an explicit user consent/onboarding design. Credentials
must remain outside UI state, queue payloads, logs, manifests, and source
control. Do not interpret a connected-looking account record, mocked test, or
queued row as a successful remote publication.

Desktop one-time scheduling is local-only. See [`scheduling.md`](scheduling.md)
for UTC, catch-up, claim recovery, shutdown, and offline-dispatch policy.

## Desktop credential storage

The desktop supports explicit YouTube connect/reconnect through Windows
Credential Manager only. SQLite retains an opaque reference; there is no
plaintext settings, configuration, log, diagnostic, backup, or fallback store.
Onboarding requires user consent and still does not enable remote publishing.
Existing encrypted legacy records remain opaque and are never exported or
migrated automatically.
