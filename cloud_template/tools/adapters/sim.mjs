// ХАВФСИЗ СИМУЛЯЦИЯ: ҳақиқий тармоққа чиқмайди. "Платформа" журнали (sim_ledger) ҳар бир пост неча марта қабул қилинганини санайди.
import { createHash } from "node:crypto";
export async function publish({ acct, item, db }) {
  db.sim_ledger ??= {};
  const n = (db.sim_ledger[item.key] = (db.sim_ledger[item.key] || 0) + 1);          // платформага ҳар бир уриниш
  if (item.sim && item.sim.fail_first >= item.attempts) {
    const e = new Error("симуляция: сўровлар лимити (429)"); e.kind = item.sim.kind || "rate_limit"; db.sim_ledger[item.key]--; throw e;
  }
  const id = "sim_" + createHash("sha256").update(item.key).digest("hex").slice(0, 12);
  return { post_id: id, url: "https://sim.moonlight.invalid/p/" + id, accepted_calls: n };
}
