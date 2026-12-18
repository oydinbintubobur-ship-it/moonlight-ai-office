// Телефондан келган шифрланган буйруқ (GitHub Issue). Фақат тўғри махфий сўз билан шифрланганлари қабул қилинади.
// Булутда фақат "plan_decision" (режани тасдиқлаш/рад) бажарилади; AI керак бўлганлар (task, rework) очиқ қолади.
import { loadDb, saveDb, log, commit, sync, now } from "./db.mjs";
import { decrypt, pass } from "./enc.mjs";
sync();
let cmd; try { cmd = JSON.parse(new TextDecoder().decode(await decrypt(Buffer.from((process.env.ISSUE_BODY || "").trim(), "base64"), pass()))); } catch { console.log("RESULT=invalid"); process.exit(0); }
const db = await loadDb();
if (cmd.type === "plan_decision") {
  const it = db.plan.find((p) => p.key === cmd.key);
  if (!it) { console.log("RESULT=notfound"); process.exit(0); }
  if (["published", "publishing"].includes(it.status)) { console.log("RESULT=toolate"); process.exit(0); }
  if (cmd.decision === "approve") { it.approved = true; if (["awaiting_approval", "skipped_policy"].includes(it.status)) { it.status = "scheduled"; it.error = null; } }
  else if (cmd.decision === "reject") { it.approved = false; it.status = "rejected"; }
  log(db, `plan_decision ${cmd.decision} ${it.key} (телефондан)`); await saveDb(db); commit("қарор: " + it.key + " " + cmd.decision);
  console.log("RESULT=applied:" + it.status);
} else console.log("RESULT=local");   // AI вазифа — компьютердаги панел олади
