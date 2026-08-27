const MUAPI_BASE = "https://api.muapi.ai/api/v1";

function json(value, status = 200) {
  return new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });
}

function authorized(request, env) {
  return request.headers.get("authorization") === `Bearer ${env.DESKTOP_API_TOKEN}`;
}

async function addJob(request, env) {
  if (!authorized(request, env)) return json({ error: "unauthorized" }, 401);
  let body;
  try { body = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
  const accountId = Number(body.account_id);
  const when = new Date(body.scheduled_at);
  const title = String(body.title || "").trim().slice(0, 150);
  const objectKey = String(body.object_key || "").trim();
  const idem = String(body.idempotency_key || "").trim();
  if (!Number.isInteger(accountId) || accountId <= 0 || !objectKey || !idem || !title || Number.isNaN(when.getTime())) {
    return json({ error: "invalid_job" }, 400);
  }
  if (when.getTime() < Date.now() - 60_000) return json({ error: "scheduled_time_is_past" }, 409);
  const existing = await env.DB.prepare("SELECT id,status,scheduled_at FROM tiktok_jobs WHERE idempotency_key=?").bind(idem).first();
  if (existing) return json(existing, 200);
  const id = crypto.randomUUID();
  const token = crypto.randomUUID().replaceAll("-", "") + crypto.randomUUID().replaceAll("-", "");
  const now = new Date().toISOString();
  await env.DB.prepare(`INSERT INTO tiktok_jobs
    (id,idempotency_key,account_id,object_key,media_token,title,scheduled_at,status,created_at,updated_at)
    VALUES (?,?,?,?,?,?,?,'queued',?,?)`).bind(id, idem, accountId, objectKey, token, title, when.toISOString(), now, now).run();
  return json({ id, status: "queued", scheduled_at: when.toISOString() }, 201);
}

async function jobStatus(request, env, id) {
  if (!authorized(request, env)) return json({ error: "unauthorized" }, 401);
  const job = await env.DB.prepare("SELECT id,status,scheduled_at,publish_id,last_error FROM tiktok_jobs WHERE id=?").bind(id).first();
  return job ? json(job) : json({ error: "not_found" }, 404);
}

async function media(request, env, id, token) {
  const job = await env.DB.prepare("SELECT object_key,status,media_token FROM tiktok_jobs WHERE id=?").bind(id).first();
  if (!job || token !== job.media_token || !["publishing", "processing"].includes(job.status)) return new Response("Not found", { status: 404 });
  const object = await env.MEDIA.get(job.object_key);
  if (!object) return new Response("Not found", { status: 404 });
  const headers = new Headers();
  object.writeHttpMetadata(headers);
  headers.set("etag", object.httpEtag);
  headers.set("cache-control", "private, no-store");
  return new Response(object.body, { headers });
}

async function muapi(path, env, init = {}) {
  const response = await fetch(`${MUAPI_BASE}${path}`, { ...init, headers: { "x-api-key": env.MUAPI_API_KEY, "content-type": "application/json", ...(init.headers || {}) } });
  if (!response.ok) throw new Error(`provider_http_${response.status}`);
  return response.json();
}

async function processJob(job, env) {
  const now = new Date().toISOString();
  if (job.status === "queued") {
    const claimed = await env.DB.prepare("UPDATE tiktok_jobs SET status='publishing',attempts=attempts+1,updated_at=? WHERE id=? AND status='queued'").bind(now, job.id).run();
    if (!claimed.meta.changes) return;
    try {
      const mediaUrl = `${env.PUBLIC_BASE_URL}/media/${job.id}/${job.media_token}`;
      const result = await muapi("/tiktok-publish", env, { method: "POST", body: JSON.stringify({
        account_id: job.account_id, media_url: mediaUrl, title: job.title,
        privacy_level: "PUBLIC_TO_EVERYONE", allow_comment: true, allow_duet: true, allow_stitch: true
      }) });
      if (!result.request_id) throw new Error("provider_missing_request_id");
      await env.DB.prepare("UPDATE tiktok_jobs SET status='processing',request_id=?,updated_at=? WHERE id=?").bind(result.request_id, now, job.id).run();
    } catch (error) {
      const retry = Number(job.attempts || 0) + 1 < 3;
      await env.DB.prepare("UPDATE tiktok_jobs SET status=?,last_error=?,updated_at=? WHERE id=?").bind(retry ? "queued" : "failed", String(error.message).slice(0, 120), now, job.id).run();
    }
    return;
  }
  if (job.status === "processing" && job.request_id) {
    try {
      const result = await muapi(`/predictions/${encodeURIComponent(job.request_id)}/result`, env);
      const status = String(result.status || "").toLowerCase();
      if (["completed", "succeeded"].includes(status)) {
        const output = result.output && typeof result.output === "object" ? result.output : {};
        await env.MEDIA.delete(job.object_key);
        await env.DB.prepare("UPDATE tiktok_jobs SET status='completed',publish_id=?,media_token='',updated_at=? WHERE id=?").bind(String(output.publish_id || result.publish_id || "confirmed"), now, job.id).run();
      } else if (["failed", "cancelled", "canceled"].includes(status)) {
        await env.DB.prepare("UPDATE tiktok_jobs SET status='failed',last_error='provider_failed',updated_at=? WHERE id=?").bind(now, job.id).run();
      }
    } catch (error) {
      await env.DB.prepare("UPDATE tiktok_jobs SET last_error=?,updated_at=? WHERE id=?").bind(String(error.message).slice(0, 120), now, job.id).run();
    }
  }
}

async function tick(env) {
  const due = await env.DB.prepare("SELECT * FROM tiktok_jobs WHERE (status='queued' AND scheduled_at<=?) OR status='processing' ORDER BY scheduled_at LIMIT 25").bind(new Date().toISOString()).all();
  for (const job of due.results || []) await processJob(job, env);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "POST" && url.pathname === "/v1/jobs") return addJob(request, env);
    const statusMatch = url.pathname.match(/^\/v1\/jobs\/([^/]+)$/);
    if (request.method === "GET" && statusMatch) return jobStatus(request, env, statusMatch[1]);
    const match = url.pathname.match(/^\/media\/([^/]+)\/([^/]+)$/);
    if (request.method === "GET" && match) return media(request, env, match[1], match[2]);
    if (request.method === "GET" && url.pathname === "/health") return json({ ok: true });
    return json({ error: "not_found" }, 404);
  },
  async scheduled(_controller, env, ctx) { ctx.waitUntil(tick(env)); }
};
