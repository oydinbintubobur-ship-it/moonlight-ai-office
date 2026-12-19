// Moonlight media ko'prigi: o'quvchi videosini qabul qiladi -> GitHub Release (ochiq media repo) -> ochiq havola.
// O'quvchi faqat o'z kalitini biladi. GitHub tokeni FAQAT shu xizmatning sirlarida (wrangler secret), o'quvchiga berilmaydi.
const MAX_BYTES = 50 * 1024 * 1024;
const DAILY_LIMIT = 20;

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json; charset=utf-8" } });

async function sha256(text) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method === "GET" && url.pathname === "/health") return json({ ok: true });
    if (req.method !== "POST" || url.pathname !== "/upload") return json({ error: "not_found" }, 404);

    const key = req.headers.get("x-student-key") || "";
    if (!/^[A-Za-z0-9_-]{32,64}$/.test(key)) return json({ error: "unauthorized" }, 401);
    const sid = await env.KEYS.get("k:" + (await sha256(key)));
    if (!sid || !/^[a-z0-9-]{1,32}$/.test(sid)) return json({ error: "unauthorized" }, 401);

    if ((req.headers.get("content-type") || "") !== "video/mp4") return json({ error: "only_mp4" }, 415);
    const len = Number(req.headers.get("content-length") || 0);
    if (!len || len > MAX_BYTES) return json({ error: "bad_size", max_mb: 50 }, 413);

    const day = new Date().toISOString().slice(0, 10).replace(/-/g, "");
    const ck = "n:" + sid + ":" + day;
    const used = Number((await env.KEYS.get(ck)) || 0);
    if (used >= DAILY_LIMIT) return json({ error: "daily_limit" }, 429);

    const body = await req.arrayBuffer();
    if (body.byteLength > MAX_BYTES) return json({ error: "bad_size", max_mb: 50 }, 413);
    const head = new Uint8Array(body.slice(4, 8));
    if (String.fromCharCode(...head) !== "ftyp") return json({ error: "not_mp4" }, 415);

    if (!env.GH_TOKEN) return json({ error: "bridge_not_configured" }, 503);
    const gh = {
      authorization: "Bearer " + String(env.GH_TOKEN).replace(/\s+/g, ""),
      "user-agent": "moonlight-bridge",
      accept: "application/vnd.github+json",
    };
    const repo = env.GH_OWNER + "/" + env.GH_REPO;
    const tag = sid + "-" + Date.now();
    const rel = await fetch("https://api.github.com/repos/" + repo + "/releases", {
      method: "POST",
      headers: { ...gh, "content-type": "application/json" },
      body: JSON.stringify({ tag_name: tag, name: tag, body: "student video" }),
    });
    if (!rel.ok) return json({ error: "github_release_failed", status: rel.status }, 502);
    const relData = await rel.json();
    const up = await fetch(
      "https://uploads.github.com/repos/" + repo + "/releases/" + relData.id + "/assets?name=video.mp4",
      { method: "POST", headers: { ...gh, "content-type": "video/mp4" }, body },
    );
    if (!up.ok) return json({ error: "github_upload_failed", status: up.status }, 502);
    const asset = await up.json();
    await env.KEYS.put(ck, String(used + 1), { expirationTtl: 172800 });
    return json({ ok: true, url: asset.browser_download_url });
  },
};
