// Moonlight AI Office API (шахсий логин, шифрланган маълумот узатиш, оффлайн навбатдан келган буйруқлар).
// Worker шифрланган маълумотни ОЧА ОЛМАЙДИ: махфий сўз унда йўқ, фақат логин текширгичи (verifier) бор.
const enc = new TextEncoder();
const iso = (t = Date.now()) => new Date(t).toISOString();
const json = (o, s = 200, h = {}) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...h } });
const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const SESSION_DAYS = 30, MAX_FAILS = 5, LOCK_MS = 15 * 60000;
const DATA_RE = /^(index|db|snap)\.enc$|^v\/[A-Za-z0-9_.-]{3,90}\.enc$/;

function same(a, b) { a = String(a || ""); b = String(b || ""); if (!a || a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; }
async function hmac(secret, msg) {
  const k = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64u(await crypto.subtle.sign("HMAC", k, enc.encode(msg)));
}
async function makeToken(env) { const exp = Math.floor(Date.now() / 1000) + SESSION_DAYS * 86400; return { token: exp + "." + await hmac(env.SESSION_SECRET, "ml1." + exp), exp }; }
async function authed(req, env) {
  const t = (req.headers.get("authorization") || "").replace(/^Bearer /, ""), [exp, sig] = t.split(".");
  if (!env.SESSION_SECRET || !exp || !sig || +exp < Date.now() / 1000) return false;
  return same(sig, await hmac(env.SESSION_SECRET, "ml1." + exp));
}
export const ghFetch = (env, path, init = {}) => fetch((env.GH_API || "https://api.github.com") + path, { ...init, headers: { Authorization: "Bearer " + env.GH_TOKEN, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "moonlight-scheduler", ...(init.headers || {}) } });

export async function dispatchCmd(env, id, body) {
  if (!env.GH_TOKEN) return "GH_TOKEN йўқ";
  try {
    const r = await ghFetch(env, `/repos/${env.GH_REPO}/actions/workflows/${env.GH_WORKFLOW}/dispatches`, { method: "POST", body: JSON.stringify({ ref: env.GH_REF || "main", inputs: { cmd: body } }) });
    if (r.status === 204) { await env.DB.prepare("UPDATE cmds SET status='dispatched', note=NULL WHERE id=?").bind(id).run(); return null; }
    const e = "GitHub " + r.status; await env.DB.prepare("UPDATE cmds SET note=? WHERE id=?").bind(e, id).run(); return e;
  } catch (e) { return String(e.message).slice(0, 80); }
}

export async function handleApi(req, env, url) {
  const p = url.pathname, now = iso();
  if (p === "/api/login" && req.method === "POST") {
    const ip = req.headers.get("cf-connecting-ip") || "?", row = await env.DB.prepare("SELECT n, until FROM auth_fail WHERE ip=?").bind(ip).first();
    if (row && row.until && row.until > now) return json({ error: "Кўп уриниш. 15 дақиқадан кейин қайта уриниб кўринг." }, 429);
    const b = await req.json().catch(() => ({}));
    if (env.LOGIN_VERIFIER && env.SESSION_SECRET && same(b.v, env.LOGIN_VERIFIER)) {
      await env.DB.prepare("DELETE FROM auth_fail WHERE ip=?").bind(ip).run();
      return json(await makeToken(env));
    }
    const n = ((row && row.until && row.until <= now ? 0 : row?.n) || 0) + 1, lock = n >= MAX_FAILS;
    await env.DB.prepare("INSERT INTO auth_fail (ip,n,until,updated_at) VALUES (?,?,?,?) ON CONFLICT(ip) DO UPDATE SET n=?, until=?, updated_at=?")
      .bind(ip, lock ? 0 : n, lock ? iso(Date.now() + LOCK_MS) : null, now, lock ? 0 : n, lock ? iso(Date.now() + LOCK_MS) : null, now).run();
    return json({ error: "Махфий сўз нотўғри" }, 401);
  }
  if (p === "/api/pull" || p === "/api/ack") {                      // компьютердаги панел учун (алоҳида сир)
    if (!same((req.headers.get("authorization") || "").replace(/^Bearer /, ""), env.PULL_TOKEN)) return json({ error: "рухсат йўқ" }, 401);
    if (p === "/api/pull") { const r = await env.DB.prepare("SELECT id, body FROM cmds WHERE kind='local' AND status='new' ORDER BY created_at LIMIT 20").all(); return json({ cmds: r.results }); }
    const b = await req.json().catch(() => ({})), ids = (Array.isArray(b.ids) ? b.ids : []).filter((x) => /^[\w-]{8,64}$/.test(x)).slice(0, 20);
    for (const id of ids) await env.DB.prepare("UPDATE cmds SET status='pulled', note=? WHERE id=? AND kind='local'").bind(String(b.note || "").slice(0, 60), id).run();
    return json({ acked: ids.length });
  }
  if (!(await authed(req, env))) return json({ error: "кириш керак" }, 401);
  if (p === "/api/check") return json({ ok: true });
  if (p.startsWith("/api/data/") && req.method === "GET") {
    const f = p.slice("/api/data/".length);
    if (!DATA_RE.test(f)) return json({ error: "топилмади" }, 404);
    const big = f.startsWith("v/");
    const r = await fetch(`${env.DATA_BASE || "https://raw.githubusercontent.com/" + env.GH_REPO + "/main/data"}/${f}`, { cf: { cacheTtl: big ? 86400 : 20, cacheEverything: true } });
    if (r.status === 404) return json({ error: "йўқ" }, 404);
    if (!r.ok) return json({ error: "манба " + r.status }, 502);
    return new Response(r.body, { headers: { "content-type": "application/octet-stream", "cache-control": big ? "private, max-age=86400" : "no-store" } });
  }
  if (p === "/api/cmd" && req.method === "POST") {
    const b = await req.json().catch(() => ({}));
    if (!/^[\w-]{8,64}$/.test(b.id || "") || !["plan_decision", "local"].includes(b.kind) || typeof b.body !== "string" || b.body.length < 40 || b.body.length > 20000 || !/^[A-Za-z0-9+/=]+$/.test(b.body)) return json({ error: "нотўғри буйруқ" }, 400);
    const ins = await env.DB.prepare("INSERT OR IGNORE INTO cmds (id,kind,body,status,created_at) VALUES (?,?,?, 'new', ?)").bind(b.id, b.kind, b.body, now).run();
    if (ins.meta.changes === 0) { const e = await env.DB.prepare("SELECT status FROM cmds WHERE id=?").bind(b.id).first(); return json({ ok: true, dup: true, status: e?.status }); }
    if (b.kind === "plan_decision") await dispatchCmd(env, b.id, b.body);     // эплолмаса — cron қайта уринади
    return json({ ok: true, dup: false });
  }
  if (p === "/api/sched" && req.method === "GET") {
    const c = await env.DB.prepare("SELECT status, COUNT(*) n FROM jobs GROUP BY status").all();
    const r = await env.DB.prepare("SELECT substr(key,1,40) k, status, attempts, run_at, run_url FROM jobs ORDER BY run_at DESC LIMIT 6").all();
    const q = await env.DB.prepare("SELECT kind, status, COUNT(*) n FROM cmds GROUP BY kind, status").all();
    return json({ now, jobs: Object.fromEntries(c.results.map((x) => [x.status, x.n])), recent: r.results, cmds: q.results });
  }
  return json({ error: "топилмади" }, 404);
}
