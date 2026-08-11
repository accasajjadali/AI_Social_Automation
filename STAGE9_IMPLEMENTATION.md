# Stage 9 implementation specification — AI Creator Workstation (v0.3.0)

## Baseline and mission

**Baseline:** Version 0.2.0 is frozen. Stages 1–8 are complete. The desktop,
SQLite persistence, publishing queue/scheduler, credential boundaries, recovery
controls, and offline-safe composition are established and must be preserved.

**Mission:** evolve AI Media Studio into an offline-first AI creator workstation
for the reviewable workflow below. Stage 9 does not weaken current publishing
governance or make an AI provider, browser, network request, or remote publish
an implicit side effect.

```text
Import video → analyze content → generate metadata → generate subtitles
→ generate thumbnail prompts → assemble publishing package → review
→ schedule → publish
```

## Cross-cutting architecture rules

- Keep business logic Qt-free. Widgets render immutable state and send explicit
  commands only; they do not own sessions, providers, credentials, or network
  clients.
- Use additive SQLite models/migrations only. Preserve existing user media,
  projects, schedules, queue entries, credentials, and pilot evidence.
- Define an injected `AiProvider` protocol plus deterministic fake and local
  implementations before any hosted provider. Future OpenAI, Gemini, Claude,
  and local-LLM adapters implement that protocol and remain replaceable.
- Offline is the default. A provider action requires an explicit user command,
  provider readiness, disclosed data scope, bounded request/cost policy, and
  sanitized audit record. No prompt, response, key, OAuth material, or raw
  exception is written to logs, diagnostics, queue payloads, or backups unless
  specifically approved as user-authored project content.
- Treat generated content as editable suggestions, never as an automatic
  publish/schedule action. Existing preflight, activation, kill switch,
  private-pilot constraints, and user confirmation remain authoritative.
- Maintain deterministic tests using injected fakes, fixed clocks, temporary
  SQLite databases/files, and no sleeps, network calls, real models, image
  generation, or provider credentials.

---

## S9.1 — AI Metadata Studio and Channel Profiles

**Purpose:** generate a reviewable publishing metadata package from local media
and creator direction.

**Scope:** title variants (SEO, viral, search), hooks, long/short descriptions,
tags, hashtags, CTA, pinned comment, playlist/category suggestions, and
publish-time suggestions. Reusable Channel Profiles define a channel’s tone,
audience, policy, target platforms, and default metadata constraints.

**Architecture:** add a Qt-free metadata service that accepts a normalized
content brief plus an injected `AiProvider`. It returns typed, attributable,
editable suggestions with provider/model/version metadata and safe validation
issues. It does not schedule or publish.

**UI changes:** a Metadata Studio page/panel with profile picker, brief editor,
explicit Generate action, grouped suggestions, copy/apply controls, comparison
history, and clear offline/provider-unavailable status.

**Data model changes:** additive `channel_profiles`, `metadata_generation_runs`,
and `metadata_suggestions` records. Store user-approved content and safe
provenance; never provider credentials or raw transport data.

**Dependencies:** S9.0 provider contracts (implemented first), existing media
asset/project repository, publishing draft/preflight services.

**Acceptance criteria:** generation is explicit and cancelable; all result
types validate platform limits locally; profile defaults are reusable; a user
can edit/apply a result into an existing draft; provider failure leaves drafts
unchanged; offline fake-provider tests cover all suggestion groups.

**Security considerations:** prompt data disclosure is visible before external
provider use; redact secrets from provider errors; enforce bounded request size
and audit only safe identifiers/outcomes.

**Rollback strategy:** new records are additive and removable without changing
existing drafts; disable the provider binding to return to manual metadata.

**Estimated Codex runs:** 6. **Complexity:** High.

---

## S9.2 — Viral Subtitle Studio

**Purpose:** turn transcript/cue data into editable style packages for review
and future rendering.

**Scope:** presets for Alex Hormozi, MrBeast, TikTok Viral, Instagram Reels,
Podcast, Factory, Nature, Luxury, Football, Finance, History, Crime, and Kids.
Each defines font, animation intent, highlight/emoji rules, safe areas, timing,
line breaking, word emphasis, export settings, and future renderer hints.

**Architecture:** keep existing exact rational subtitle timing. Introduce an
immutable preset domain model and pure style/line-break planner. Renderer
integration remains a later injected boundary; no preset causes media mutation.

**UI changes:** Subtitle Studio preset gallery, safe-area preview overlay,
editable cue inspector, accessibility/readability warnings, and explicit
SRT/VTT/JSON-style-package export.

**Data model changes:** additive `subtitle_presets`, `subtitle_style_versions`,
and optional project-level `subtitle_package` association. Existing cues and
tracks remain unchanged and preserve numerator/denominator timing.

**Dependencies:** Stage 5 subtitle persistence, media metadata, optional S9.0
provider contract for transcript/cue suggestions.

**Acceptance criteria:** every named preset validates deterministically;
customization never mutates the built-in preset; cue timing remains exact;
exports are reproducible; renderer hints are data only; no real render runs in
tests.

**Security considerations:** subtitle text is user content; provider submission
is explicit and follows the provider disclosure policy.

**Rollback strategy:** disable/delete additive style records; existing subtitle
tracks remain usable with manual/default style.

**Estimated Codex runs:** 7. **Complexity:** High.

---

## S9.3 — Thumbnail Studio

**Purpose:** produce reviewable thumbnail concepts and prompts without requiring
an image-generation vendor.

**Scope:** concepts, prompts, on-image text, CTR estimate, templates, history,
and future image-generation handoff.

**Architecture:** a provider-neutral concept service produces typed prompt
packages. A future `ImageGenerationProvider` is separate from `AiProvider` and
is never auto-invoked by generation or publishing workflows.

**UI changes:** concept board, template selector, prompt/text editor, safe
preview placeholders, estimated CTR explanation, version history, and explicit
Export Prompt action.

**Data model changes:** additive `thumbnail_templates`, `thumbnail_concepts`,
and `thumbnail_revisions`, optionally linked to a media asset/project.

**Dependencies:** S9.0 contracts, S9.1 Channel Profiles, existing media asset
library and future image provider approval.

**Acceptance criteria:** concepts are editable/versioned; templates validate
safe text area/length; CTR is clearly heuristic unless backed by approved data;
no bitmap is generated or uploaded by default.

**Security considerations:** prompts may contain proprietary creative details;
provider sharing requires explicit consent and safe audit details.

**Rollback strategy:** remove additive concepts/templates; existing media and
publishing drafts are unaffected.

**Estimated Codex runs:** 5. **Complexity:** Medium.

---

## S9.4 — Hook Studio

**Purpose:** generate and compare alternative first-five-second openings for a
creator to review.

**Scope:** multiple hook styles, alternative openings, quality scoring, and
retention estimates with explanations and uncertainty labels.

**Architecture:** pure scoring/selection contracts distinguish deterministic
local heuristics from a future provider estimate. Hook suggestions are metadata
only; they do not rewrite source media or timeline clips automatically.

**UI changes:** hook cards, style filters, score rationale, compare/select,
copy-to-script controls, and a manual “apply to project notes” action.

**Data model changes:** additive `hook_generation_runs`, `hook_variants`, and
`hook_review_decisions` linked to a project/media asset.

**Dependencies:** S9.0 provider contracts; optional S9.1 profile/tone defaults;
existing project notes or draft model.

**Acceptance criteria:** every score exposes its source/heuristic label;
selection is reversible; no timeline mutation occurs without explicit user
edit; fake-provider runs are deterministic.

**Security considerations:** do not claim predictive accuracy as fact; redact
provider failures and avoid silent external analysis.

**Rollback strategy:** remove additive suggestions/decisions without affecting
source media or project timeline.

**Estimated Codex runs:** 4. **Complexity:** Medium.

---

## S9.5 — SEO Intelligence

**Purpose:** give creators transparent, local-first quality feedback for a
publishing package.

**Scope:** SEO score, CTR estimate, keyword coverage, competition estimate,
description/tag quality, and missing recommendations.

**Architecture:** implement a deterministic local rules engine first. Define a
future market-data adapter interface but do not scrape or fetch data in this
section. Scores include factors, confidence, and limitations.

**UI changes:** SEO scorecard beside Metadata Studio with prioritized findings,
platform-specific limit checks, and “apply recommendation” only after review.

**Data model changes:** additive `seo_evaluations`, factor/result rows, and
optional approved-keyword lists in Channel Profiles.

**Dependencies:** S9.1 metadata types, existing publishing preflight and
platform-capability validation.

**Acceptance criteria:** same input gives same result; unsupported claims are
avoided; recommendations do not enqueue/schedule/publish; local evaluations
work fully offline.

**Security considerations:** no competitor or account data is sent externally
by local scoring; provider enhancement is opt-in.

**Rollback strategy:** evaluations are derived/additive and can be discarded.

**Estimated Codex runs:** 4. **Complexity:** Medium.

---

## S9.6 — Competitor Intelligence Architecture

**Purpose:** define a lawful, provider-neutral future analysis boundary without
implementing scraping.

**Scope:** model/UX architecture for comparing titles, descriptions,
thumbnails, hooks, hashtags, upload frequency, and content gaps from creator-
supplied or approved future data sources.

**Architecture:** define importable `CompetitorDataSource` and normalized
snapshot contracts only. Sources must state authorization, source timestamp,
scope, and retention policy. No web scraping, browser automation, API client,
or scheduled collection is in scope.

**UI changes:** disabled/coming-soon Competitor Intelligence page explaining
that analysis requires a future approved data source; allow manual CSV/JSON
planning import only if separately approved.

**Data model changes:** proposed additive `competitor_profiles`,
`competitor_snapshots`, and `competitor_findings`; no remote identifiers beyond
user-supplied public channel references.

**Dependencies:** legal/platform policy decision, S9.0 data-source contracts,
S9.5 local scoring presentation.

**Acceptance criteria:** no scraping code or network activity exists; disabled
UI makes scope clear; contracts reject opaque/secret source payloads.

**Security considerations:** public data still has terms/privacy/retention
constraints; never store auth headers, cookies, or unapproved API data.

**Rollback strategy:** leave feature disabled and omit optional tables from an
initial migration until a source is approved.

**Estimated Codex runs:** 2. **Complexity:** Low (architecture only).

---

## S9.7 — Bulk Creator

**Purpose:** prepare many publishing packages without bypassing review or
existing queue governance.

**Scope:** bulk metadata generation, template application, package assembly,
bulk review, and bulk scheduling proposals.

**Architecture:** an explicit batch controller coordinates individual package
commands using existing batch/import patterns. Each item retains its own
identity, validation, review decision, cancellation state, and idempotency
key. Bulk publish remains a future explicit action and is never automatic.

**UI changes:** batch workspace, item table, template/profile selection,
per-item issues, selected-item regenerate/apply controls, review gate, and
clear “schedule proposals only” labeling.

**Data model changes:** additive `creator_batches`, `creator_batch_items`,
and `package_review_decisions`; references existing media/projects/drafts.

**Dependencies:** S9.1, S9.2, S9.3, S9.5, existing queue/schedule preflight.

**Acceptance criteria:** a partial failure never corrupts other items; batch
actions are resumable/cancelable; each schedule still passes existing preflight
and requires explicit confirmation; no secrets/media bytes enter batch payloads.

**Security considerations:** bound batch sizes/provider cost; require visible
data-sharing scope per action; never enable remote dispatch by batch creation.

**Rollback strategy:** cancel/unlink derived batch records while preserving
independent drafts and schedules.

**Estimated Codex runs:** 6. **Complexity:** High.

---

## S9.8 — Analytics Studio

**Purpose:** present historical performance and explainable recommendations
from approved local/imported analytics data.

**Scope:** views, CTR, retention, watch time, subscriber growth, best/worst
performers, historical trends, and AI recommendations.

**Architecture:** offline-first analytics repository and normalized metric
snapshots. Future platform analytics adapters are distinct from publishing
adapters and require their own scopes, consent, rate limits, and policy review.
Support manual/imported data before remote collection.

**UI changes:** Analytics dashboard with source/freshness labels, filters,
accessible charts/tables, empty state, and explanation for every recommendation.

**Data model changes:** additive `analytics_sources`, `analytics_snapshots`,
`analytics_metric_points`, and `analytics_recommendations` with source/time
provenance.

**Dependencies:** approved data-source policy; S9.0 provider contracts for
recommendation text; existing project/publishing identifiers.

**Acceptance criteria:** no data source means a truthful empty dashboard;
metrics preserve source timestamps; charts have table alternatives; AI advice
is labeled suggestion; no analytics collection begins without an approved source.

**Security considerations:** minimize account scopes, retain only approved
metrics, redact errors, and exclude credential material from snapshots/exports.

**Rollback strategy:** derived snapshots can be removed without affecting local
publishing data.

**Estimated Codex runs:** 6. **Complexity:** High.

---

## S9.9 — Prompt Library

**Purpose:** make reusable, reviewable creative prompt packs a first-class
offline asset.

**Scope:** packs such as Production Revealed, Majestic Revival, Nature by
Pieces, Football, Finance, and future channels. Each pack stores tone, writing
style, title/description/thumbnail/subtitle strategy, CTA, and emoji policy.

**Architecture:** immutable versioned prompt-pack domain values plus a local
repository and resolver used by S9.1–S9.4. Packs contain no provider secrets or
hidden execution instructions.

**UI changes:** Prompt Library list, pack editor, version history, validation,
duplicate/import/export, and explicit assignment to a Channel Profile.

**Data model changes:** additive `prompt_packs`, `prompt_pack_versions`, and
`channel_profile_prompt_packs` association.

**Dependencies:** Channel Profiles from S9.1; provider contracts only for
consumption, not storage.

**Acceptance criteria:** packs are reusable/versioned; resolving a pack is
deterministic; invalid/sensitive placeholder markers are rejected; changes do
not retroactively alter prior generation provenance.

**Security considerations:** prevent packs from storing credential-like strings
or instructions to bypass user consent/provider policy.

**Rollback strategy:** deactivate a version/association; generated content
retains its recorded provenance.

**Estimated Codex runs:** 4. **Complexity:** Medium.

---

## S9.10 — AI Creator Agent (architecture only)

**Purpose:** specify a future explicit orchestration command, “Publish today’s
video,” without implementing autonomous publishing.

**Scope:** planning contracts for coordinating metadata, thumbnail prompts,
subtitle package, package review, schedule proposal, and existing publish
confirmation.

**Architecture:** define a future `CreatorAgentPlan` with named, inspectable,
idempotent steps. The agent may prepare a plan only; a human must approve each
content application, schedule, and publish action. Existing activation,
preflight, queue generation, credential, kill-switch, and confirmation layers
remain outside and above the agent.

**UI changes:** future Agent Plan page with plan preview, per-step rationale,
cost/data-sharing disclosure, approval/cancel controls, and audit trail. No
single-click live publish button is in this Stage 9 section.

**Data model changes:** proposed additive `creator_agent_plans`,
`creator_agent_steps`, and `creator_agent_approvals`, preserving explicit human
decisions and safe outcome codes.

**Dependencies:** S9.1–S9.5, S9.7, S9.9, plus existing governance/preflight/
activation services. Live execution additionally requires external policy and
release approval.

**Acceptance criteria:** a plan is deterministic with fakes; plan generation
does not mutate, schedule, or publish; every execution-capable step requires a
separate approval; cancellation is idempotent; unsafe/unavailable provider
state fails closed.

**Security considerations:** prohibit delegated credential access, hidden tool
calls, background publishing, opaque prompts, and automatic retry after
ambiguous remote completion.

**Rollback strategy:** plans are additive and cancellable; no completed
publishing record is reversed or remotely deleted by agent rollback.

**Estimated Codex runs:** 5. **Complexity:** High (architecture/prototype only).

---

## Recommended implementation order

1. **S9.0 prerequisite (included in S9.1):** provider contracts, provider
   readiness/settings, cost/request bounds, fake provider, audit/redaction
   policy, and offline composition tests.
2. **S9.9 Prompt Library** and Channel Profile foundations in **S9.1**.
3. **S9.1 AI Metadata Studio** and **S9.5 SEO Intelligence**.
4. **S9.2 Viral Subtitle Studio**, then **S9.3 Thumbnail Studio** and
   **S9.4 Hook Studio**.
5. **S9.7 Bulk Creator** after individual package review flows are stable.
6. **S9.8 Analytics Studio** after an approved local/import source contract.
7. **S9.6 Competitor Intelligence** contracts only, pending legal/provider
   approval.
8. **S9.10 AI Creator Agent** last, as a plan/review architecture only.

## Release, testing, and operations impact

- Expected release version: **0.3.0**.
- Estimated implementation sections: **10**.
- Estimated implementation runs: **49** (range 42–58), excluding external
  approval/onboarding/provider procurement time.
- Estimated difficulty: **High**.
- Expected repository impact: approximately 30–50 additive application,
  domain, repository, migration, GUI, documentation, and test files. No
  architecture rewrite, database reset, or breaking API is permitted.
- Testing strategy: 140–200 new deterministic tests across provider contracts,
  prompt/profile persistence, generation validation, subtitle timing/styles,
  SEO scoring, batch atomicity, analytics snapshots, UI smoke tests, security
  redaction, migration/backup, and regression suites.

## Major risks and external dependencies

- **Provider/data governance:** OpenAI, Gemini, Claude, and local LLM adapters
  require separate consent, pricing, privacy, retention, availability, and
  model-version decisions. No provider is mandatory for offline use.
- **Image generation:** requires a separately approved provider, cost/rights
  policy, and output moderation; it is not included in initial implementation.
- **Analytics/competitor data:** platform terms, approved APIs, scopes, quotas,
  and legal review are required. Scraping is explicitly out of scope.
- **Quality claims:** CTR, retention, SEO, competition, and hook scores must be
  described as heuristics or sourced estimates, never guaranteed outcomes.
- **Cost and privacy:** batch/agent workflows need explicit request limits,
  user confirmation, cancellation, and auditability.
- **Release boundary:** all Stage 8 security controls, frozen architecture,
  additive migrations, offline default, remote-dispatch controls, and clean
  machine acceptance requirements remain in force.

## Intentionally out of scope for Stage 9 implementation

- Automatic/unsupervised remote publishing or publishing without confirmation.
- New live Facebook, Instagram, or TikTok integrations.
- Web scraping, browser automation, hidden provider fallback, or cloud lock-in.
- Provider credential storage outside the approved secret-store policy.
- Actual image generation/rendering, competitor crawling, or analytics polling
  until separately approved provider/data-source milestones.
- Architecture rewrites, database resets, breaking API changes, or removal of
  completed security controls.

---

## S9.0 — AI Provider Foundation completion checkpoint

**Status: COMPLETE (local/offline foundation).**

- [x] Added one injected `AiEngine` and `AiProvider` protocol; future AI features have a single provider boundary.
- [x] Registered OpenAI, Gemini, Claude, Grok, DeepSeek, Ollama, and Mock provider identities. Only deterministic Mock is functional; all others are disabled placeholders with no SDK, credential access, or network behavior.
- [x] Added secret-free default/feature provider selection, capability declarations, temperature, max-token, JSON, streaming, image, and vision capability state.
- [x] Added a status-only AI Providers desktop page and Qt-free controller. It exposes provider state only; it cannot view or edit credentials.
- [x] Integrated exactly one engine through the existing desktop composition root. Remote publishing remains unchanged and disabled by default.
- [x] Added deterministic focused coverage for registration, selection, capabilities, offline fallback, disabled errors, mock output, injection, and status UI.

**Next tracker item:** S9.1 — AI Metadata Studio and Channel Profiles.

**Verification (2026-08-01):** focused S9.0 and desktop-bootstrap coverage:
13 passed; full repository suite: 902 passed; compilation and diff checks
passed. No provider network client, credential lookup, or remote publishing
behavior was added.
