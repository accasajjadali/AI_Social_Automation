# Social platform setup

This desktop application stores OAuth credentials only in Windows Credential
Manager. Account connection does not enable publishing, and no upload starts
without the existing review and confirmation gates.

## Public compliance pages

- Website: https://ai-media-studio.sajjadali2025.chatgpt.site/
- Privacy policy: https://ai-media-studio.sajjadali2025.chatgpt.site/privacy
- Terms: https://ai-media-studio.sajjadali2025.chatgpt.site/terms
- Data deletion: https://ai-media-studio.sajjadali2025.chatgpt.site/data-deletion

## Meta: Facebook Pages and Instagram

Use one Meta developer app for the Facebook Pages and linked Instagram
professional accounts that the authorizing Facebook user is permitted to
manage. Configure these localhost redirect values exactly:

```text
http://localhost:8766/meta-oauth/callback
```

Required publishing permissions are:

```text
pages_show_list
pages_read_engagement
pages_manage_posts
instagram_basic
instagram_content_publish
business_management
```

In **Accounts**:

1. Select **Add Social Account**.
2. Choose Facebook Page or Instagram professional account.
3. Enter a local display name and the exact numeric Page or Instagram account
   ID. Never enter an access token.
4. Select the new row and choose **Connect/Reconnect**.
5. Enter the Meta App ID, App Secret, and optional Facebook Login for Business
   Configuration ID.
6. Complete Facebook consent in the browser.
7. Confirm that the desktop row reports connected.

The application exchanges the authorization result for longer-lived Meta
credentials, matches the exact selected destination, and stores only the
resulting account credential material through Windows Credential Manager.

The Meta app can remain in development mode for accounts owned by or assigned
to app roles. Broader users require Meta App Review and app publication.

## TikTok

Create a Desktop app with Login Kit and Content Posting API. Configure this
redirect exactly, including the final slash:

```text
http://localhost:8767/tiktok-oauth/callback/
```

Request only these scopes:

```text
user.info.basic
video.upload
video.publish
```

In **Accounts**:

1. Select **Add Social Account** and choose TikTok.
2. Enter a display name. Leave the account ID blank so authorization discovers
   the exact Open ID.
3. Select the new row and choose **Connect/Reconnect TikTok**.
4. Enter the TikTok Client Key and Client Secret.
5. Complete TikTok consent in the browser.
6. Confirm that the row reports connected.

TikTok requires explicit confirmation for the selected video and for its music
usage. These confirmations are stored with the exact queued item and older
records without them fail before any network request.

Unaudited TikTok clients are restricted to `SELF_ONLY`. Public direct posting
must stay disabled until TikTok approves the app and Content Posting audit. The
review submission also requires a demo video showing the real end-to-end
desktop flow; do not submit a placeholder recording.

## YouTube

The desktop callback port is 8765. Select the OAuth desktop-client JSON from the
Accounts page and complete Google consent. Folder-to-Publish requires a verified
private pilot before scheduled automatic uploads can be enabled.

Scheduled public publishing is a separate opt-in. Approved videos upload
privately in advance, and YouTube's native `publishAt` setting changes them to
public at the assigned time. The desktop and computer must be running for the
advance upload.

## Safe operating order

1. Connect one exact account.
2. Map one source folder to that account.
3. Scan and analyze.
4. Review metadata and approve the draft or explicitly approve the reviewed
   batch.
5. Render and assign a slot.
6. Complete the private pilot where required.
7. Enable only the desired scheduling mode.
8. Verify the first remote result on the platform before expanding the batch.

Original source videos are never modified. Never commit or paste OAuth secrets,
tokens, credential files, local databases, or Windows Credential Manager
material into GitHub.
