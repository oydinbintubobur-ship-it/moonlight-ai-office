// node tools/guard.mjs — "эртанги контент камида 24 соат олдин тайёр"ни назорат қилади ва иловага огоҳлантириш ёзади.
import { loadDb, saveDb, loadIndex, log, alert, commit, sync, now } from "./db.mjs";
import { existsSync } from "node:fs";
sync(); const db = await loadDb(), idx = await loadIndex(), t = Date.now(), out = [];
for (const it of db.plan) {
  if (["published", "failed", "skipped_policy", "rejected"].includes(it.status)) continue;
  const vid = idx.find((v) => v.id === it.video_id), lead = (Date.parse(it.due) - Date.parse(vid?.ts || now())) / 3600000;
  const ready = vid && existsSync("data/" + vid.file) && vid.status !== "rejected";
  if (!ready) { alert(db, "noviddeo:" + it.key, `${it.key}: видео тайёр эмас`); out.push("видео йўқ " + it.key); }
  else if (lead < 24 && Date.parse(it.due) - t > 0 && !it.late_ok) { alert(db, "late:" + it.key, `${it.key}: видео жойлашдан фақат ${lead.toFixed(1)} соат олдин тайёр бўлди (қоида: ≥24 соат)`); out.push("кеч " + it.key); }
  if (!it.approved && Date.parse(it.due) - t < 24 * 3600000 && Date.parse(it.due) > t) { alert(db, "unappr:" + it.key, `${it.key}: 24 соатдан кам қолди, лекин режа ҲАЛИ ТАСДИҚЛАНМАГАН`); out.push("тасдиқсиз " + it.key); }
}
// ҳар бир автоматик аккаунт учун эртанги кунда режа борми
const tom = new Date(t + 86400000).toISOString().slice(0, 10);
for (const a of db.accounts.filter((a) => a.auto && a.daily)) if (!db.plan.some((p) => p.account === a.id && p.due.startsWith(tom))) { alert(db, `noplan:${a.id}:${tom}`, `${a.id} учун ${tom} (эртага) режа йўқ`); out.push(`режа йўқ ${a.id} ${tom}`); }
await saveDb(db); commit("guard"); console.log(out.join("\n") || "огоҳлантириш йўқ");
