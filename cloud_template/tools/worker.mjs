// node tools/worker.mjs  — муддати келган постларни жойлайди. AI/Claude'га БОҒЛИҚ ЭМАС.
import { loadDb, saveDb, loadIndex, log, alert, commit, sync, now } from "./db.mjs";
import { randomUUID } from "node:crypto";
import { existsSync } from "node:fs";
const ADAPTERS = { sim: () => import("./adapters/sim.mjs"), instagram: () => import("./adapters/instagram.mjs") };
const BACKOFF_MIN = [5, 15, 60], STALE_MIN = 30;
const min = (m) => new Date(Date.now() + m * 60000).toISOString();
if (!sync()) { console.error("sync хато"); process.exit(1); }
let db = await loadDb(); const idx = await loadIndex(), t = now();
const out = [];
// 1) "publishing" ҳолатида қотиб қолганлар: ЭҲТИЁТ — қайта жойламасдан, текширувга
for (const it of db.plan) if (it.status === "publishing" && Date.now() - Date.parse(it.started) > STALE_MIN * 60000) {
  it.status = "needs_review"; alert(db, "stale:" + it.key, `${it.key}: жойлаш узилган, платформада борлигини қўлда текширинг (иккиланиб жойлаш хавфи)`); log(db, "needs_review " + it.key); out.push("needs_review " + it.key);
}
// 2) муддати келганлар
const due = db.plan.filter((i) => ["scheduled", "retry"].includes(i.status) && i.due <= t && (!i.next_try || i.next_try <= t)).sort((a, b) => a.due.localeCompare(b.due));
for (const it of due) {
  const acct = db.accounts.find((a) => a.id === it.account), vid = idx.find((v) => v.id === it.video_id);
  const stop = (st, msg) => { it.status = st; it.error = msg; log(db, `${it.key}: ${st} — ${msg}`); out.push(`${st} ${it.key}`); };
  if (!acct || !acct.auto) { stop("skipped_policy", "аккаунтга автоматик жойлаш рухсати берилмаган"); continue; }
  if (!it.approved) { stop("skipped_policy", "режа тасдиқланмаган"); continue; }
  if (!vid || vid.status === "rejected" || !existsSync("data/" + vid.file)) { stop("failed", "тайёр видео файли йўқ ёки рад этилган"); continue; }
  // ҚУЛФ: "publishing"ни ёзиб, push қиламиз. Push ўтмаса — бошқа жараён бор, ЖОЙЛАМАЙМИЗ.
  it.status = "publishing"; it.attempts = (it.attempts || 0) + 1; it.attempt_id = randomUUID(); it.started = now(); it.caption = (vid.caption || "") + "\n" + (vid.hashtags || []).join(" ");
  await saveDb(db);
  if (!commit(`қулф: ${it.key} уриниш ${it.attempts}`)) { console.error("қулф олинмади, ўтказиб юборилди:", it.key); process.exit(3); }
  let res;
  try {
    res = await (await ADAPTERS[acct.adapter]()).publish({ acct, item: it, db });
  } catch (e) {
    const kind = e.kind || "transient";
    if (kind !== "permanent" && it.attempts < (it.max || 4)) { it.status = "retry"; it.next_try = min((it.backoff || BACKOFF_MIN)[Math.min(it.attempts - 1, (it.backoff || BACKOFF_MIN).length - 1)]); it.error = `${kind}: ${e.message}`; log(db, `${it.key}: хато (${kind}), қайта уриниш ${it.next_try}`); out.push(`retry ${it.key}`); }
    else { it.status = "failed"; it.error = `${kind}: ${e.message}`; alert(db, "fail:" + it.key, `${it.key} жойланмади: ${e.message}`); log(db, `${it.key}: failed ${e.message}`); out.push(`failed ${it.key}`); }
    await saveDb(db); if (!commit(`натижа: ${it.key} ${it.status}`)) process.exit(4); continue;
  }
  it.status = "published"; it.post_id = res.post_id; it.url = res.url; it.published_at = now(); it.error = null; log(db, `${it.key}: жойланди ${res.post_id}`); out.push(`published ${it.key} ${res.post_id}`);
  await saveDb(db);
  let ok = commit(`натижа: ${it.key} published`); for (let i = 0; !ok && i < 3; i++) { sync(); db = await loadDb(); const x = db.plan.find((p) => p.key === it.key); Object.assign(x, it); await saveDb(db); ok = commit(`натижа (қайта): ${it.key}`); }
}
await saveDb(db); commit("worker тугади");
console.log(out.join("\n") || "бажариш керак иш йўқ");
