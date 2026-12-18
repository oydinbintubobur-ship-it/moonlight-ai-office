// node tools/ingest.mjs add <id> <version> <plan.json> <video.mp4> <status>   |   node tools/ingest.mjs status <id> <status>
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
mkdirSync("data/v", { recursive: true });
import { encrypt, decrypt, pass } from "./enc.mjs";
const P = pass(), IDX = "data/index.enc";
const load = async () => (existsSync(IDX) ? JSON.parse(new TextDecoder().decode(await decrypt(readFileSync(IDX), P))) : []);
const save = async (a) => writeFileSync(IDX, await encrypt(new TextEncoder().encode(JSON.stringify(a)), P));
const [cmd, ...a] = process.argv.slice(2);
const items = await load();
if (cmd === "add") {
  const [id, ver, planF, vid, status] = a, plan = JSON.parse(readFileSync(planF, "utf8"));
  const file = `v/${id}_v${ver}.enc`;
  writeFileSync("data/" + file, await encrypt(readFileSync(vid), P));
  const rec = { id, version: +ver, file, status, hook: plan.hook, points: plan.points, cta: plan.cta, caption: plan.caption, hashtags: plan.hashtags, ts: new Date().toISOString() };
  const i = items.findIndex((x) => x.id === id);
  if (i >= 0) items[i] = rec; else items.unshift(rec);
} else if (cmd === "status") {
  const it = items.find((x) => x.id === a[0]); if (it) it.status = a[1];
}
await save(items);
console.log("ok", items.length);
