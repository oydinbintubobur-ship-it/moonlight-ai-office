# 🌙 Moonlight AI Office

**Фақат шу ҳаволани Claude Code'га юборинг — у Moonlight AI жамоасини ўзи ўрнатади:**

```
https://github.com/oydinbintubobur-ship-it/moonlight-ai-office — шуни ўрнат
```

Сиз фақат: аккаунтга кирасиз, махфий калитни ўзингиз файлга қўясиз, QR'ни скан қиласиз ва керакли розиликни берасиз. Қолганини Claude қилади, ҳар қадамни текширади ва узилса қолган жойидан давом этади.

> **Claude учун:** `CLAUDE.md` ни, кейин `SETUP.md` ни ўқи ва қадамларни ўзинг бажар (`python setup/bootstrap.py run`). Репо ҳали компьютерда бўлмаса: `git clone https://github.com/oydinbintubobur-ship-it/moonlight-ai-office ~/moonlight-ai-office`.

## Ўқувчи учун
Тўлиқ ўзбекча қўлланма: [`INSTALL.md`](INSTALL.md) · муаммолар: [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) · коннекторлар (ҳақиқий имкониятлар ва чекловлар): [`connectors/connectors.json`](connectors/connectors.json) · агентлар: [`agents/README.md`](agents/README.md).

## Нима ўрнатилади

| Қисм | Нима қилади | Қандай |
|---|---|---|
| **AI CEO** | Топшириқни тушунади, ишни тақсимлайди, оддий саволга ўзи жавоб беради | Claude Code обунаси (API калитсиз) |
| **AI Marketing** | Тасдиқланган билим базаси (KB) асосида бриф ва контент матни | KB + бренд овози + тақиқланган ваъдалар |
| **AI Creator** | Сценарий ва 9:16 видео (Remotion + FFmpeg), «Тайёр ишлар»га қўяди | Локал рендер, пулсиз |
| **AI Sales** | Лидларни сифатлайди (контактсиз кўринишда) | `real/data/leads.json` |
| **AI IT / AI QA** | IT: диагностика (`/diagnostika`, IT топиги); QA: тезкор автотест (`/qa`, QA топиги) | `setup/doctor.py`, `tests/` — LLM'сиз, ҳақиқий текширув |
| **Telegram** | Форум-гуруҳ, топиклар (Direktor/Marketing/Creator/Sales/IT/QA/Tayyor ishlar), бошқарув боти (long polling: ташқи сервер/webhook керак эмас) | Расмий Bot API (шахсий аккаунт эмас) |
| **Овозли бошқарув** | Овозли хабар → матн → топшириқ | Локал `faster-whisper` (бепул, ихтиёрий) |
| **Булут** | Ҳар 5 дақиқада расписание, шифрланган маълумот, буйруқлар навбати | GitHub Actions + Cloudflare Worker/D1 (бепул тариф) |
| **Веб-платформа** | Телефондан кириш, агентлар ҳолати, тайёр видеолар, тасдиқ, CEO'га буйруқ | PWA, QR билан кириш |

Занжир: `телефон/Telegram → Cloudflare → компьютердаги панел → CEO → Marketing → Creator → «Тайёр ишлар»`. Ҳеч нарса **эганинг аниқ «ҳа»сисиз** жойланмайди ва юборилмайди.

## Ҳақиқат: нима ишлайди ва нима йўқ
- ✔ Агентлар занжири, KB қоидалари, тасдиқ дарвозаси, шифрланган булут маълумоти, Telegram топиклар, QR кириш, қайта бошлаш — автотест билан текширилади (`python tests/run_all.py`).
- ⚠ **Компьютер ўчиқ бўлса** агентлар ишламайди (Claude ва Remotion локал); буйруқлар булутда навбатда туради ва компьютер ёқилганда бажарилади.
- ⚠ **Instagram'га ҳақиқий жойлаш** учун Meta'нинг расмий калити керак; ўрнатишга кирмаган. «Маъқул» фақат видеони жойлашга тайёр деб белгилайди.
- ⚠ Овозли бошқарув — ихтиёрий; ўзбек тилида сифат локал модел ўлчамига боғлиқ.
- ⚠ Булут қадами эганинг ҳақиқий GitHub/Cloudflare аккаунтини талаб қилади; у фақат `--dry-run` ва сохта серверлар билан автотестдан ўтган.

## Тузилма
```
CLAUDE.md  SETUP.md  SECURITY.md      Claude йўриқномалари ва қоидалар
prompts/                              ҳар қадам учун батафсил йўриқнома (00–09)
setup/                                bootstrap (ҳолат, қайта бошлаш), telegram, cloud, QR
src/aico/                             агентлар, CEO, office (занжир), Telegram, овоз
dashboard/                            локал панел, автоюргизиш скриптлари
creator/                              Remotion видео студияси
cloudflare/scheduler/                 Worker: cron + PWA + API
cloud_template/                       studio репо шаблони (Actions, шифрлаш асбоблари)
.claude/agents/  skills/              агент таърифлари ва кундалик иш skill'и
tests/                                автотестлар
ci/tests.yml.example                  GitHub Actions CI (ўз репонгизга `.github/workflows/tests.yml` қилиб кўчиринг)
```

## Қўлда ўрнатиш (Claude'сиз)
```
python setup/bootstrap.py run      # эга иши керак бўлса тўхтайди (код 3), ёзилган йўриқномани бажаринг, яна run
python setup/bootstrap.py status
python tests/run_all.py
```

## Манбалар ва лицензия
Лойиҳа MIT лицензияси билан. «Битта ҳавола → Claude ўзи ўрнатади» ва «қадамма-қадам промптлар + ҳолат файли» ғояси [nurbekumaraliev/WhatsApp-Telegram-Instagram-YouTube-TikTok-Video-Yasayman](https://github.com/nurbekumaraliev/WhatsApp-Telegram-Instagram-YouTube-TikTok-Video-Yasayman) репосидан илҳомланган; у лицензиясиз бўлгани учун ундан **код ёки матн кўчирилмаган**. Ундаги хавфли усуллар (`irm | iex`, текширилмаган `main` архивлар, шахсий Telegram/WhatsApp аккаунтини норасмий улаш) бу ерда ишлатилмайди.
