# TikTok cloud scheduler

This Worker publishes explicitly public TikTok posts through MuAPI even while the desktop is off. Jobs are stored in D1; media stays private in R2 and is exposed through an unguessable Worker URL only while MuAPI is processing it.

## Deploy

1. `npm install`
2. `npx wrangler login`
3. `npx wrangler d1 create ai-media-studio-tiktok`
4. Replace `REPLACE_AFTER_D1_CREATE` in `wrangler.toml` with the returned database ID.
5. `npx wrangler d1 execute ai-media-studio-tiktok --remote --file schema.sql`
6. `npx wrangler secret put MUAPI_API_KEY`
7. `npx wrangler secret put DESKTOP_API_TOKEN`
8. Set `PUBLIC_BASE_URL` as a Worker environment variable after the first deploy.
9. `npx wrangler deploy`

Never commit either secret. The Worker uses `PUBLIC_TO_EVERYONE` only; it is not a private-posting tool.
