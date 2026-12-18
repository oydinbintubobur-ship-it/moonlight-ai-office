# -*- coding: utf-8 -*-
"""Telegram: токенни текширади, форум-гуруҳни топади, агент топикларини яратади ва ботга боғлайди.
Токенни фақат эга .env га ўзи қўяди; бу скрипт уни экранга/логга чиқармайди."""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
from aico.telegram_api import Telegram, TelegramError  # noqa: E402

AGENT_OF = {"direktor": "ceo", "marketing": "marketing", "creator": "creator", "sales": "sales", "it": "it", "qa": "qa", "tayyor ishlar": "ready", "hisobotlar": "reports"}


def _tg():
    env = common.all_env()
    return Telegram(env), env


def check_token():
    tg, _ = _tg()
    me = tg.call("getMe")
    return me


def discover(tg, env, wait_s=0):
    """Форум-гуруҳни ва эгасини топади: эга гуруҳга ботни қўшиб, ичида истаган хабар ёзиши керак.
    Фақат битта гуруҳ ва битта эга аниқланса .env га ёзилади (бошқа одамлар хабари инобатга олинмайди)."""
    deadline = time.time() + wait_s
    while True:
        ups = tg.call("getUpdates", {"limit": 100, "timeout": 0})
        cands = {}
        for u in ups:
            m = u.get("message") or {}
            ch, frm = m.get("chat", {}), m.get("from", {})
            if ch.get("type") == "supergroup" and ch.get("is_forum") and frm.get("id") and not frm.get("is_bot"):
                cands.setdefault(ch["id"], set()).add(frm["id"])
        if len(cands) == 1:
            gid, owners = next(iter(cands.items()))
            if len(owners) == 1:
                return gid, next(iter(owners))
            return gid, None
        if time.time() >= deadline:
            return None, None
        time.sleep(3)


def create_topics(tg, gid, names):
    common.ensure_real_workspace()
    state_p = common.ROOT / "real" / "workspace" / "telegram" / "state.json"
    state_p.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = json.loads(state_p.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    st.setdefault("topics", {})
    have = {t.get("name"): k for k, t in st["topics"].items()}
    made = []
    for n in names:
        if n in have:
            continue
        r = tg.call("createForumTopic", {"chat_id": gid, "name": n})
        st["topics"][str(r["message_thread_id"])] = {"name": n, "agent": AGENT_OF.get(n.lower())}
        made.append(n)
    tmp = state_p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, state_p)
    return made


def run(names, wait_s=0):
    """Қайтаради (status, note)."""
    env = common.all_env()
    if not env.get("TELEGRAM_BOT_TOKEN"):
        return "waiting_user", "TELEGRAM_BOT_TOKEN бўш: @BotFather орқали бот яратиб, токенни .env га ўзингиз қўйинг"
    try:
        tg = Telegram(env)
        me = tg.call("getMe")
        if not env.get("TELEGRAM_GROUP_ID") or not env.get("TELEGRAM_OWNER_USER_ID"):
            gid, owner = discover(tg, env, wait_s)
            if not gid:
                return "waiting_user", "Бот @%s тайёр. Форум-гуруҳ (Topics ёқилган) яратинг, ботни админ қилиб (топик бошқариш ҳуқуқи билан) қўшинг ва гуруҳда бирор хабар ёзинг" % me.get("username")
            common.set_env_value(common.ROOT / ".env", "TELEGRAM_GROUP_ID", str(gid))
            if owner:
                common.set_env_value(common.ROOT / ".env", "TELEGRAM_OWNER_USER_ID", str(owner))
            env = common.all_env()
            tg = Telegram(env)
        if not env.get("TELEGRAM_OWNER_USER_ID"):
            return "waiting_user", "Гуруҳда бир нечта киши ёзган: TELEGRAM_OWNER_USER_ID ни .env га ўзингиз қўйинг"
        if not names:
            try:
                names = json.loads((common.ROOT / "config" / "company.json").read_text(encoding="utf-8")).get("telegram_topics")
            except Exception:
                names = None
        names = names or ["Direktor", "Marketing", "Creator", "Sales", "IT", "QA", "Tayyor ishlar", "Hisobotlar"]
        made = create_topics(tg, int(env["TELEGRAM_GROUP_ID"]), names)
        return "done", "бот @%s, топиклар яратилди: %s" % (me.get("username"), ", ".join(made) or "аввалдан бор")
    except TelegramError as e:
        return "error", common.redact(e)


if __name__ == "__main__":
    s, n = run(None, wait_s=int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    print(s, "-", n)
    sys.exit(0 if s == "done" else 3 if s == "waiting_user" else 1)
