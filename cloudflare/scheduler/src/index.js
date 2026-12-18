// Moonlight AI scheduler (Cloudflare Worker, бепул тариф). Вазифа: ишончли вақт ўлчагич.
// Ҳар 5 дақиқада: (1) жорий слот учун вазифа яратади, (2) муддати келганларни ЭГАЛЛАЙДИ (атомик), (3) GitHub Actions workflow'ни
// ишга туширади, (4) ишга тушганини текширади, (5) кечиккан/қотганларни тиклайди. Шифрланган маълумотни ЎҚИМАЙДИ, калитлари йўқ.
import { handleApi, dispatchCmd } from "./api.js";
const MAX_ATTEMPTS = 5, LEASE_MS = 2 * 60000, CONFIRM_TIMEOUT_MS = 10 * 60000, GAP_SLOTS = 2;
const iso = (t = Date.now()) => new Date(t).toISOString();

export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(tick(env, event.scheduledTime || Date.now())); },
  async fetch(req, env) {
    const u = new URL(req.url);
    if (u.pathname.startsWith("/api/")) return handleApi(req, env, u);
    if (u.pathname === "/health") return json({ ok: true, now: iso() });
    if (!authOk(req, env)) return json({ error: "рухсат йўқ" }, 401);
    if (u.pathname === "/status") return json(await status(env));
    if (u.pathname === "/task" && req.method === "POST") {
      const b = await req.json().catch(() => ({}));
      if (!b.key || !/^[\w:.@|-]{3,80}$/.test(b.key)) return json({ error: "key нотўғри" }, 400);
      const run_at = b.run_at ? new Date(b.run_at).toISOString() : iso();
      const r = await env.DB.prepare("INSERT OR IGNORE INTO jobs (key,kind,workflow,run_at,status,updated_at) VALUES (?,?,?,?, 'pending', ?)").bind("task:" + b.key, "task", b.workflow || env.GH_WORKFLOW, run_at, iso()).run();
      return json({ created: r.meta.changes === 1 });
    }
    if (u.pathname === "/tick" && env.ALLOW_MANUAL_TICK === "1") { await tick(env, Date.now()); return json({ ok: true }); }   // фақат локал синов учун
    return json({ error: "топилмади" }, 404);
  },
};

function json(o, s = 200) { return new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json; charset=utf-8" } }); }
function authOk(req, env) {
  const t = (req.headers.get("authorization") || "").replace(/^Bearer /, ""), s = env.STATUS_TOKEN || "";
  if (!s || t.length !== s.length) return false;
  let d = 0; for (let i = 0; i < s.length; i++) d |= t.charCodeAt(i) ^ s.charCodeAt(i); return d === 0;
}
const gh = (env, path, init = {}) => fetch((env.GH_API || "https://api.github.com") + path, { ...init, headers: { Authorization: "Bearer " + env.GH_TOKEN, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "moonlight-scheduler", ...(init.headers || {}) } });

export async function tick(env, nowMs) {
  const slotMs = (+env.SLOT_MIN || 5) * 60000, slot = Math.floor(nowMs / slotMs) * slotMs, now = iso(nowMs);
  // 1) Кечиккан слотлар (Worker узилган бўлса): битта "recovery" вазифа — ops.yml барча муддати келган постларни ўзи олади
  const last = await env.DB.prepare("SELECT run_at FROM jobs WHERE kind IN ('tick','recovery') ORDER BY run_at DESC LIMIT 1").first();
  if (last && slot - Date.parse(last.run_at) > GAP_SLOTS * slotMs) {
    const missed = Math.round((slot - Date.parse(last.run_at)) / slotMs) - 1;
    await env.DB.prepare("INSERT OR IGNORE INTO jobs (key,kind,workflow,run_at,status,note,updated_at) VALUES (?,?,?,?, 'pending', ?, ?)")
      .bind("recovery@" + iso(slot), "recovery", env.GH_WORKFLOW, iso(slot), `${missed} та слот ўтказиб юборилган (охиргиси ${last.run_at}), тикланмоқда`, now).run();
  }
  // 2) Жорий слот вазифаси: калит бир хил бўлгани учун cron икки марта ишласа ҳам битта ёзув
  await env.DB.prepare("INSERT OR IGNORE INTO jobs (key,kind,workflow,run_at,status,updated_at) VALUES (?,?,?,?, 'pending', ?)").bind("tick@" + iso(slot), "tick", env.GH_WORKFLOW, iso(slot), now).run();
  // 3) Муддати келганларни эгаллаш ва юбориш (GitHub токени йўқ бўлса — вазифалар pending қолади, уриниш сарфланмайди)
  if (!env.GH_TOKEN) return;
  const due = await env.DB.prepare("SELECT key, workflow, attempts FROM jobs WHERE run_at <= ? AND (status='pending' OR (status='claimed' AND lease_until < ?)) ORDER BY run_at LIMIT 8").bind(now, now).all();
  for (const j of due.results) {
    if (j.attempts >= MAX_ATTEMPTS) { await env.DB.prepare("UPDATE jobs SET status='failed', updated_at=? WHERE key=?").bind(now, j.key).run(); continue; }
    const claim = await env.DB.prepare("UPDATE jobs SET status='claimed', attempts=attempts+1, lease_until=?, updated_at=? WHERE key=? AND (status='pending' OR (status='claimed' AND lease_until < ?))")
      .bind(iso(nowMs + LEASE_MS), now, j.key, now).run();
    if (claim.meta.changes !== 1) continue;                       // бошқа ижрочи олиб бўлган
    try {
      const r = await gh(env, `/repos/${env.GH_REPO}/actions/workflows/${j.workflow}/dispatches`, { method: "POST", body: JSON.stringify({ ref: env.GH_REF || "main" }) });
      if (r.status !== 204) throw new Error("GitHub " + r.status + " " + (await r.text()).slice(0, 120));
      await env.DB.prepare("UPDATE jobs SET status='dispatched', dispatched_at=?, error=NULL, updated_at=? WHERE key=?").bind(now, now, j.key).run();
    } catch (e) {
      await env.DB.prepare("UPDATE jobs SET status='pending', error=?, updated_at=? WHERE key=?").bind(String(e.message).slice(0, 200), now, j.key).run();   // кейинги слотда қайта уринади
    }
  }
  // 3б) Булутда бажарилиши керак буйруқлар (плани тасдиқлаш): биринчи уриниш эплолмаган бўлса, қайта юбориш
  const cm = await env.DB.prepare("SELECT id, body FROM cmds WHERE kind='plan_decision' AND status='new' ORDER BY created_at LIMIT 3").all();
  for (const c of cm.results) await dispatchCmd(env, c.id, c.body);
  // 4) Юборилганларни текшириш: GitHub'да ҳақиқатан run пайдо бўлдими?
  const disp = await env.DB.prepare("SELECT key, workflow, dispatched_at FROM jobs WHERE status='dispatched' LIMIT 8").all();
  for (const j of disp.results) {
    try {
      const since = iso(Date.parse(j.dispatched_at) - 60000).slice(0, 19) + "Z";
      const r = await gh(env, `/repos/${env.GH_REPO}/actions/workflows/${j.workflow}/runs?event=workflow_dispatch&created=%3E%3D${since}&per_page=5`);
      const d = await r.json();
      if (r.ok && d.workflow_runs && d.workflow_runs.length) await env.DB.prepare("UPDATE jobs SET status='done', run_url=?, updated_at=? WHERE key=?").bind(d.workflow_runs[0].html_url, now, j.key).run();
      else if (nowMs - Date.parse(j.dispatched_at) > CONFIRM_TIMEOUT_MS) await env.DB.prepare("UPDATE jobs SET status='pending', error='GitHub run пайдо бўлмади, қайта уринилади', updated_at=? WHERE key=?").bind(now, j.key).run();
    } catch { /* кейинги слотда */ }
  }
  // 5) Тозалаш: 7 кундан эски якунланганлар
  await env.DB.prepare("DELETE FROM cmds WHERE status IN ('dispatched','pulled') AND created_at < ?").bind(iso(nowMs - 14 * 86400000)).run();
  await env.DB.prepare("DELETE FROM jobs WHERE status IN ('done','failed') AND updated_at < ?").bind(iso(nowMs - 7 * 86400000)).run();
}

async function status(env) {
  const c = await env.DB.prepare("SELECT status, COUNT(*) n FROM jobs GROUP BY status").all();
  const r = await env.DB.prepare("SELECT key, kind, status, attempts, run_at, dispatched_at, run_url, error, note FROM jobs ORDER BY run_at DESC LIMIT 15").all();
  return { now: iso(), counts: Object.fromEntries(c.results.map((x) => [x.status, x.n])), recent: r.results };
}
