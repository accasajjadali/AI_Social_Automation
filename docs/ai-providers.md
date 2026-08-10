# AI provider foundation

AI Media Studio is offline-first. Stage 9.0 establishes a single `AiEngine`
and `AiProvider` protocol for future creative-assistance features. Features do
not import OpenAI, Gemini, Claude, Grok, DeepSeek, Ollama, or other provider
SDKs directly.

The desktop currently enables only the deterministic local **Mock** provider.
The other named providers are visible as disabled placeholders so users can
understand capability plans without configuring, storing, or exposing a key.
No provider request is made during startup, refresh, restore, or page display.

Provider selection defaults, feature overrides, temperature, and token limits
are secret-free local settings. Credentials, prompts, conversations, raw
responses, and raw exceptions are not persisted, logged, included in
diagnostics, backups, queue payloads, or status pages. Any future hosted
provider integration must use an opaque Windows Credential Manager reference,
explicit user action, bounded request policy, and sanitized audit status.

## Metadata assistance

Stage 10 uses this same engine for one `metadata` feature. Channel Profiles and
metadata results are local writing data, not credential stores. The Metadata
Studio sends a typed request to the provider-neutral application service; that
service is injected with the configured engine and cannot instantiate a vendor
provider. The deterministic Mock provider supports all Stage 10 output types
offline. No prompt, history, raw response, secret, or provider transport is
persisted by the metadata workflow.
