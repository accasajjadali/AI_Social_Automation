# Platform support matrix

| Platform or capability | Repository state | Supported end-user claim |
| --- | --- | --- |
| Folder-to-Publish local workflow | Folder mapping, scan, local AI draft, explicit review/batch approval, render, and local slot assignment are implemented | Original source videos remain unchanged; remote work still follows platform-specific gates. |
| YouTube private pilot | Real resumable transport, exact-channel verification, and explicit one-video pilot are wired | One explicitly confirmed private pilot can be uploaded and verified. |
| YouTube native scheduling | Separate post-pilot public opt-in passes a future `publishAt` while uploading privately in advance | YouTube can make an approved video public at its assigned time after the user enables this exact mapping. |
| Facebook Page video | Meta OAuth exact-Page selection and Graph Page-video transport are wired | Requires a connected permitted Page, approved Meta permissions, and an explicit queued upload. |
| Instagram Reels | Meta OAuth exact linked-professional-account selection and resumable Reel transport are wired | Requires a connected professional account, approved Meta permissions, and an explicit queued upload. |
| TikTok direct post | Desktop OAuth/PKCE, creator-info checks, compliant chunk transfer, status polling, and consent gates are wired | Unaudited clients are private-only. Public direct posting remains blocked until TikTok audit approval. |
| Scheduler records | Durable local schedule/queue models with fail-closed activation | Local automation requires the desktop and computer to remain running unless the platform has accepted a native future release time. |

All integrations require platform developer configuration, appropriate scopes,
an exact authorized destination account, and the application's explicit
approval gates. A connected account never enables publishing by itself.
Credentials remain outside UI state, queue payloads, logs, manifests, and source
control.

See [social platform setup](social-platform-setup.md) for callbacks,
permissions, onboarding, and current external-review limitations.

## Desktop credential storage

The Accounts screen supports explicit YouTube, Meta, and TikTok
connect/reconnect. Credential material is stored through Windows Credential
Manager; SQLite keeps only opaque references. OAuth client secrets are used in
memory for the user-started authorization and are not written to application
configuration.

Disconnecting removes the local credential material. It does not delete remote
posts or revoke the provider grant automatically; use the provider's own account
settings when remote revocation is also required.
