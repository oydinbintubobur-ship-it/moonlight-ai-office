# 04. Агентлар ва панел

Занжир: **AI CEO** топшириқни тушунади → **AI Marketing** (KB асосида бриф) → **AI Creator** (сценарий + Remotion видео) → «Тайёр ишлар». **AI Sales** — лидлар бўлса сифатлаш (`real/data/leads.json`).
Ҳеч нарса жойланмайди; видео фақат «тайёр» ҳолатига тушади.

1. REAL панел (локал, фақат 127.0.0.1):
   `AICO_MODE=real PYTHONUTF8=1 python dashboard/server.py --env real --mode llm --alias-port 8791` (орқа фонда; логи `runtime/panel_real.log`). Порт: 8778 (ва 8791).
2. Агентлар ҳолати: `GET http://127.0.0.1:8778/api/office` (ишлаяпти/кутаяпти/хатолик). Топшириқ: панелдаги CEO қутиси ёки Telegram «Direktor» топиги ёки веб-платформа.
3. **Синов (сохта LLM, пулсиз):** `python tests/test_office.py`. **Ҳақиқий синов:** панелга битта оддий вазифа бер («AI билан вақт тежаш ҳақида 15 сонияли Reels видео тайёрла») ва далил кўрсат: вазифа ID, ҳар агент босқичи, `real/content/out/*.mp4` (ffprobe: 1080×1920, 15 с), «Тайёр ишлар»да `ready`.
4. LLM бюджети: соатига 40 чақирув ва соатига 8 топшириқ (Claude обунасини асраш). Ошиб кетса, панел рад этади.
5. Агент ишламаса: `runtime/panel_real.log`, `real/workspace/office/tasks.json` (босқичлар ва хато матни). «Қайта уриниш»: `POST /api/office/retry {id}`.
