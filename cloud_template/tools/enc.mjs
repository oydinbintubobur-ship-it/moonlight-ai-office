// AES-256-GCM + PBKDF2(SHA-256, 200000). Формат: "MLA1" | salt(16) | iv(12) | ciphertext. Калит: STUDIO_PASSPHRASE (env).
import { readFileSync, writeFileSync } from "node:fs";
const subtle = globalThis.crypto.subtle;
async function key(pass, salt) {
  const base = await subtle.importKey("raw", new TextEncoder().encode(pass), "PBKDF2", false, ["deriveKey"]);
  return subtle.deriveKey({ name: "PBKDF2", salt, iterations: 200000, hash: "SHA-256" }, base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}
export async function encrypt(buf, pass) {
  const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = new Uint8Array(await subtle.encrypt({ name: "AES-GCM", iv }, await key(pass, salt), buf));
  const out = new Uint8Array(4 + 16 + 12 + ct.length);
  out.set(new TextEncoder().encode("MLA1"), 0); out.set(salt, 4); out.set(iv, 20); out.set(ct, 32);
  return out;
}
export async function decrypt(buf, pass) {
  buf = new Uint8Array(buf);
  if (new TextDecoder().decode(buf.slice(0, 4)) !== "MLA1") throw new Error("формат нотўғри");
  return new Uint8Array(await subtle.decrypt({ name: "AES-GCM", iv: buf.slice(20, 32) }, await key(pass, buf.slice(4, 20)), buf.slice(32)));
}
export function pass() {
  const p = process.env.STUDIO_PASSPHRASE;
  if (!p || p.length < 12) { console.error("STUDIO_PASSPHRASE йўқ ёки қисқа"); process.exit(2); }
  return p;
}
if (process.argv[1] && process.argv[1].endsWith("enc.mjs")) {
  const [mode, i, o] = process.argv.slice(2);
  const data = readFileSync(i);
  writeFileSync(o, mode === "enc" ? await encrypt(data, pass()) : await decrypt(data, pass()));
}
