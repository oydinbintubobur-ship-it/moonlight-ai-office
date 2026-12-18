// node tools/plan.mjs add <key> <video_id> <account> <due_iso> <approved:0|1> [simFailFirst]   |   node tools/plan.mjs account <id> <platform> <handle> <adapter> <auto:0|1> <daily:0|1>
import { loadDb, saveDb, log, commit, sync, now } from "./db.mjs";
sync(); const db = await loadDb(); const [c, ...a] = process.argv.slice(2);
if (c === "account") { const [id, platform, handle, adapter, auto, daily] = a; const x = { id, platform, handle, adapter, auto: auto === "1", daily: daily === "1" }; const i = db.accounts.findIndex((q) => q.id === id); if (i >= 0) db.accounts[i] = x; else db.accounts.push(x); }
if (c === "add") {
  const [key, video_id, account, due, approved, ff, bo] = a;
  if (db.plan.some((p) => p.key === key)) { console.log("такрор: " + key + " аллақачон бор"); process.exit(0); }   // бир калит = бир пост
  const acct = db.accounts.find((x) => x.id === account);
  const it = { key, video_id, account, due, approved: approved === "1", status: approved === "1" && acct?.auto ? "scheduled" : "awaiting_approval", attempts: 0, max: 4, created: now() };
  if (bo) it.backoff = bo.split(',').map(Number);
  if (ff) it.sim = { fail_first: +ff, kind: "rate_limit" };
  db.plan.push(it); log(db, `режага қўшилди ${key} → ${account} ${due}`);
}
await saveDb(db); commit("план: " + c); console.log("ok");
