# Moonlight AI scheduler (Cloudflare Worker, бепул тариф)

Вазифа: ҳар 5 дақиқада вақтни ўлчаб, GitHub Actions `ops.yml` ни ишга туширади. Шифрланган маълумотни ўқимайди.
Калитлар кодда ЙЎҚ: `GH_TOKEN` (GitHub fine-grained токен: фақат `<СИЗНИНГ-studio-репо>`, Actions: Read and write) ва `STATUS_TOKEN` Worker Secrets'да.

## Ўрнатиш (login бўлгандан кейин)
1. `npx wrangler login`  (браузерда Cloudflare'га кириш, бир марта)
2. `npx wrangler d1 create moonlight-scheduler`  → `database_id` ни `wrangler.toml` га қўйиш
3. `npx wrangler d1 execute moonlight-scheduler --remote --file schema.sql`
4. `npx wrangler secret put GH_TOKEN` ва `npx wrangler secret put STATUS_TOKEN`
5. `npx wrangler deploy`

## Бепул лимитлар (Cloudflare ҳужжатлари, 2026-12-17 ўқилган)
Workers: 100 000 сўров/кун, 10 мс CPU/чақирув, 50 subrequest/чақирув, 5 та Cron Trigger/ҳисоб.
D1: 5 млн ўқиш/кун, 100 000 ёзиш/кун, 5 ГБ/ҳисоб (500 МБ/база), 10 база, 50 сўров/чақирув.
Бизнинг юклама: кунига 288 cron × ~10 D1 сўрови ≈ 3 000 ёзиш/ўқиш — лимитдан анча паст.
