# Desktop credential-storage policy

## Approved policy for the offline desktop

Until a Windows Credential Manager integration, platform consent flow, owner,
and recovery procedure have been reviewed and approved for a specific pilot,
the desktop uses the
**safe unavailable secret-store policy**. The application may persist only a
publishing account ID, platform, stable credential reference ID, lifecycle
state, and safe error code. It must not accept or persist a token, password,
refresh value, cookie, OAuth response, encrypted blob, or raw platform error.
Plaintext credentials are never an allowed fallback.

The current `UnavailableCredentialProvider` is deliberate: it declines storage
and reports a user-actionable unavailable state. It does not fall back to a
settings file, SQLite column, environment variable, clipboard, audit record,
or diagnostic bundle. The deterministic fake provider is test-only.

## Threat model and boundaries

Local attackers with access to the database, logs, support files, or the Qt
process state must not find reusable credentials in normal persisted data or
presentation state. Widgets receive status-only immutable values; only an
injected platform boundary may receive opaque material in a future approved
implementation. Exceptions and status messages use fixed safe codes/messages,
not secret-store, adapter, or platform exception text.

Connection lifecycle metadata is durable and idempotent. A failed metadata
write restores a store snapshot when the injected store supports one. Removing
an account must call the onboarding service's local `forget` hook before the
account record is removed; it clears the secret-store reference and its local
metadata without claiming remote revocation or remote deletion.

## Legacy encrypted credentials

Legacy `credential_records` are not read, exported, decrypted, changed, or
deleted by the desktop onboarding path. The migration planner reports a
non-destructive `reconnect_required` action. A future migration needs an
approved OS-backed store, a verified backup, a restore procedure, and an
explicit user-directed reconnect/rotation path. This keeps the current process
reversible: legacy data remains untouched.

## External requirements

Real credential storage and remote connection verification remain gated on a
Windows secret-store approval, platform developer registrations, scopes,
redirect URIs, consent review, ownership, and recovery support. The local
`connected` lifecycle state only means opaque material was available to the
approved local boundary; it is not a claim of remote authentication. No OAuth,
browser automation, SDK call, network validation, or publishing is available
from this feature.

## Stage 8 Windows Credential Manager boundary

`WindowsCredentialManagerProvider` is the only supported production-store
boundary. It accepts an injected Windows Credential Manager port and stores
opaque bytes under a namespaced local target; the database retains only the
existing secret-free `CredentialReference` and connection state. On any missing
store, unsupported platform, read failure, malformed value, expired/revoked
credential indication, or removal failure it fails closed with a stable safe
state. It never falls back to plaintext files, YAML, environment variables,
SQLite, logs, diagnostics, backups, crash reports, or repr output.

The provider is not injected into normal desktop composition yet. The explicit
consent controller records only a local acknowledgement that credentials would
remain on the local machine and that connection does not enable publishing. It
does not launch OAuth, request scopes, validate remotely, or start uploads.
Any future OAuth design must minimize scopes, use separated test accounts,
require a user-directed consent/reconnect/disconnect flow, and remain gated by
the Stage 8 release-governance policy.

## Stage 9 AI provider boundary

The AI engine does not store API keys, tokens, prompts, conversations, raw
responses, or provider exceptions. Future hosted AI-provider credentials may
only be represented by opaque Windows Credential Manager references after an
explicit provider-specific approval. The current Mock provider requires no
credential and the registered hosted-provider identities are disabled
placeholders; they make no network calls.
