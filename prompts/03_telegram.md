# 03. Telegram (`telegram`)

Расмий **Bot API** ишлатилади (шахсий аккаунт/userbot ЭМАС: бану ва хавфсизлик хавфи йўқ).

Эга иши (сен йўл кўрсатасан, у ўзи қилади):
1. Telegram'да `@BotFather` → `/newbot` → ном ва username беради → токен чиқади. Токенни **`.env` даги `TELEGRAM_BOT_TOKEN=` дан кейин ўзи қўяди** (чатга ёзмайди).
2. Янги гуруҳ яратиб, **Topics (Форум)** ёқади, ботни қўшиб **админ** қилади (ҳуқуқ: «Manage topics», хабар ўқиш/юбориш). BotFather → `/setprivacy` → Disable (гуруҳдаги ҳамма хабарни ўқиши учун).
3. Гуруҳда истаган хабар ёзади (масалан «салом»).

Сен:
- `python setup/bootstrap.py run --only telegram` (ёки `--wait 120` — гуруҳга хабарни кутади). Скрипт токенни текширади, форум-гуруҳни топади, `TELEGRAM_GROUP_ID` ва `TELEGRAM_OWNER_USER_ID` ни `.env` га ўзи ёзади (фақат гуруҳда **битта** одам ёзган бўлса; бир нечта бўлса, эгадан `OWNER_USER_ID` ни қўйишни сўра: @userinfobot), топикларни яратади (Direktor, Marketing, Creator, Sales) ва `real/workspace/telegram/state.json` га боғлайди.
- Текширув: `python tools/telegram_check.py` (фақат ўқиш).
- Ботни ишга туширма-ю, эганинг гуруҳида «/holat» жавобини кўр: `python -c "import sys;sys.path.insert(0,'src');from aico import telegram_bot;telegram_bot.main(['x','run'])"` (орқа фонда).
Хавфсизлик: бот фақат шу гуруҳ ва шу эгадан хабар қабул қилади; бошқалар `rejected` деб логга тушади.
