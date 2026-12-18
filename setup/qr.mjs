// QR кириш саҳифасини ЛОКАЛ яратади. Парол argv'да эмас, муҳит ўзгарувчисида (жараёнлар рўйхатида кўринмасин).
// Ишлатилиши: STUDIO_PASSPHRASE=... node qr.mjs <PLATFORM_URL> <чиқиш.html>
import qrcode from "qrcode-generator";
import { writeFileSync } from "node:fs";
const [url, out] = process.argv.slice(2);
const pw = (process.env.STUDIO_PASSPHRASE || "").trim();
if (!url || !out || !pw) { console.error("url, out ва STUDIO_PASSPHRASE керак"); process.exit(2); }
const qr = qrcode(0, "M");
qr.addData(url.replace(/\/$/, "") + "/#k=" + pw);
qr.make();
const svg = qr.createSvgTag({ cellSize: 8, margin: 4, scalable: true });
writeFileSync(out, `<!doctype html><meta charset="utf-8"><title>Moonlight AI — кириш QR</title>
<body style="font-family:system-ui;text-align:center;padding:24px;background:#fff;color:#111">
<h2>Телефон камераси билан скан қилинг</h2><div style="width:min(80vw,420px);margin:auto">${svg}</div>
<p>Скан қилгандан кейин бу ойнани ёпинг. Файл автоматик ўчирилади.</p></body>`);
