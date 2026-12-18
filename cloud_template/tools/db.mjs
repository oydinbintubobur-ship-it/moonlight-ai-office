// Moonlight AI Office: шифрланган "база" (data/db.enc). Ҳамма калитлар MLA1 (AES-256-GCM). Claude керак эмас.
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { encrypt, decrypt, pass } from "./enc.mjs";
export const F = "data/db.enc", IDX = "data/index.enc";
const td = new TextDecoder(), te = new TextEncoder();
export const now = () => new Date().toISOString();
export async function loadDb() {
  if (!existsSync(F)) return { version: 1, accounts: [], plan: [], alerts: [], log: [], sim_ledger: {} };
  return JSON.parse(td.decode(await decrypt(readFileSync(F), pass())));
}
export async function saveDb(db) { mkdirSync("data", { recursive: true }); writeFileSync(F, await encrypt(te.encode(JSON.stringify(db)), pass())); }
export async function loadIndex() { return existsSync(IDX) ? JSON.parse(td.decode(await decrypt(readFileSync(IDX), pass()))) : []; }
export function log(db, msg) { db.log.unshift({ ts: now(), msg }); db.log = db.log.slice(0, 300); }
export function alert(db, key, msg) { if (!db.alerts.some((a) => a.key === key && !a.closed)) db.alerts.unshift({ key, msg, ts: now() }); }
export function git(...a) { return execFileSync("git", a, { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }); }
// Ёзувни ГИТга қулф сифатида қайд этиш: push ўтмаса — false (бошқа жараён олдинроқ ёзган).
export function commit(msg) {
  try {
    git("config", "user.name", "Moonlight AI"); git("config", "user.email", "noreply@users.noreply.github.com");
    git("add", "-A", "data");
    try { git("commit", "-q", "-m", msg); } catch { return true; }          // ўзгариш йўқ
    git("push", "-q", "origin", "HEAD:main"); return true;
  } catch (e) { return false; }
}
export function sync() { try { git("pull", "--rebase", "-q", "origin", "main"); return true; } catch { return false; } }
