# 09. Хатолар ва қайта бошлаш

- Узилиш/қайта ёқилиш: `python setup/bootstrap.py run` — тайёр қадамлар ўтказилади, `check` ўтмаганлари қайта бажарилади.
- Бошидан: `python setup/bootstrap.py reset` (файлларни ўчирмайди, фақат ҳолатни).
- `npm ci` хато: Node 20+ эканини текшир; `node_modules` ни ўчириб қайта.
- Telegram 401: токен нотўғри/эскирган (@BotFather → `/token`); 409: бошқа жараён `getUpdates` қиляпти (иккинчи бот нусхасини тўхтат).
- Cloudflare 10063: workers.dev субдомен йўқ — `cloudflare_account_changes` розилигидан кейин скрипт ўзи яратади.
- GitHub Actions 403 (cron): `GH_DISPATCH_TOKEN` да «Actions: Read and write» йўқ ёки муддати тугаган.
- Видео чиқмаса: `ffmpeg -version`, `creator/remotion` да `npm ci`, биринчи рендерда Chromium юкланади (интернет керак).
- Агент `хатолик` ҳолатида: `real/workspace/office/tasks.json` даги `error`, панел логи; Claude CLI кирилганми (`claude` ишлайдими).
