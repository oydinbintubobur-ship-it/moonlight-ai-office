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

# Каноник топиклар: (сарлавҳа, агент). Агент ID топик номидан эмас, ШУ ЖАДВАЛДАН олинади (ном ўзгарса ҳам боғланиш бузилмайди).
TOPICS = [("AI CEO — Директор", "ceo"), ("Marketing", "marketing"), ("Creator", "creator"), ("SEO", "seo"), ("Sales", "sales"),
          ("IT & Automation", "it"), ("QA", "qa"), ("Тайёр ишлар", "ready"), ("Ҳисоботлар", "reports"), ("Қоидалар", "rules")]
AGENT_OF = {"ai ceo — директор": "ceo", "it & automation": "it", "тайёр ишлар": "ready", "ҳисоботлар": "reports", "қоидалар": "rules",
            "direktor": "ceo", "marketing": "marketing", "creator": "creator", "seo": "seo", "sales": "sales", "it": "it", "qa": "qa",
            "tayyor ishlar": "ready", "hisobotlar": "reports", "qoidalar": "rules"}      # эски (лотин) номлар билан орқага мослик

RULES_TEXT = ("📌 Қоидалар\n"
              "1. Вазифани фақат «AI CEO — Директор» топигига матн ёки овоз билан ёзинг.\n"
              "2. Тайёр видеолар «Тайёр ишлар»да чиқади; жойлаш фақат сиз тугмани босиб тасдиқлаганингиздан кейин.\n"
              "3. Агентлар ҳисоботи «Ҳисоботлар»да. Техник ҳолат — «IT & Automation», тестлар — «QA».\n"
              "4. Бот фақат шу гуруҳ ва битта эгадан келган хабарни қабул қилади.\n"
              "5. Паролни, токенни ва карта маълумотини бу ерга ЁЗМАНГ.")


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


def _pairs(names):
    out = []
    for n in names or []:
        if isinstance(n, (tuple, list)):
            out.append((n[0], n[1]))
        else:
            out.append((n, AGENT_OF.get(str(n).lower())))
    return out


def create_topics(tg, gid, names):
    """names: [(сарлавҳа, агент)] ёки [сарлавҳа]. Қайта ишга туширилса, борини яратмайди."""
    common.ensure_real_workspace()
    state_p = common.ROOT / "real" / "workspace" / "telegram" / "state.json"
    state_p.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = json.loads(state_p.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    st.setdefault("topics", {})
    have = {t.get("name") for t in st["topics"].values()}
    have_agents = {t.get("agent") for t in st["topics"].values() if t.get("agent")}
    made = []
    for n, agent in _pairs(names):
        if n in have or (agent and agent in have_agents):
            continue
        r = tg.call("createForumTopic", {"chat_id": gid, "name": n})
        st["topics"][str(r["message_thread_id"])] = {"name": n, "agent": agent}
        made.append(n)
    tmp = state_p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, state_p)
    post_rules(tg, gid, st, state_p)
    return made


def post_rules(tg, gid, st, state_p):
    """«Қоидалар» топигига қоидаларни бир марта ёзиб, қадайди."""
    tid = next((k for k, t in st["topics"].items() if t.get("agent") == "rules"), None)
    if not tid or st.get("rules_posted"):
        return
    try:
        m = tg.call("sendMessage", {"chat_id": gid, "message_thread_id": int(tid), "text": RULES_TEXT})
        try:
            tg.call("pinChatMessage", {"chat_id": gid, "message_id": m.get("message_id"), "disable_notification": True})
        except TelegramError:
            pass
        st["rules_posted"] = True
        state_p.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    except TelegramError:
        pass


def verify(tg=None, env=None):
    """ҲАҚИҚИЙ мавжудлик текшируви (расмий Bot API): [(текширув, ok, изоҳ)]. Симуляция эмас."""
    env = env or common.all_env()
    tg = tg or Telegram(env)
    out, me = [], {}

    def chk(name, fn):
        try:
            ok, note = fn()
        except TelegramError as e:
            ok, note = False, common.redact(e)[:120]
        out.append((name, ok, note))

    def bot():
        me.update(tg.call("getMe")); return True, "@%s" % me.get("username")
    chk("бот токени ишлайди", bot)
    gid = env.get("TELEGRAM_GROUP_ID")
    if not gid:
        out.append(("супергруппа + Forum Topics", False, "TELEGRAM_GROUP_ID йўқ"))
    elif me:
        def grp():
            c = tg.call("getChat", {"chat_id": int(gid)})
            return c.get("type") == "supergroup" and bool(c.get("is_forum")), "«%s», тури=%s, форум=%s" % (c.get("title"), c.get("type"), c.get("is_forum"))
        chk("супергруппа + Forum Topics", grp)

        def adm():
            m = tg.call("getChatMember", {"chat_id": int(gid), "user_id": me["id"]})
            return m.get("status") == "administrator" and bool(m.get("can_manage_topics")), "ҳолат=%s, топикларни бошқаради=%s" % (m.get("status"), m.get("can_manage_topics"))
        chk("бот гуруҳда админ (manage topics)", adm)
        try:
            st = json.loads((common.ROOT / "real" / "workspace" / "telegram" / "state.json").read_text(encoding="utf-8"))
        except Exception:
            st = {"topics": {}}
        have = set()
        for k, t in sorted(st.get("topics", {}).items(), key=lambda kv: int(kv[0])):
            have.add(t.get("agent") or AGENT_OF.get(str(t.get("name")).lower()))

            def topic(k=k, t=t):
                try:                      # мавжуд топикни ўша номга «ўзгартириш»: NOT_MODIFIED = топик ҳақиқатан бор
                    tg.call("editForumTopic", {"chat_id": int(gid), "message_thread_id": int(k), "name": t["name"]})
                    return True, "бор"
                except TelegramError as e:
                    if "NOT_MODIFIED" in str(e).upper():
                        return True, "бор"
                    raise
            chk("топик «%s»" % t.get("name"), topic)
        for title, agent in TOPICS:
            if agent not in have:
                out.append(("топик «%s»" % title, False, "яратилмаган"))
    ch = env.get("TELEGRAM_CHANNEL_ID")
    if ch and me:
        def chan():
            c = tg.call("getChat", {"chat_id": int(ch)})
            m = tg.call("getChatMember", {"chat_id": int(ch), "user_id": me["id"]})
            return c.get("type") == "channel" and m.get("status") == "administrator" and bool(m.get("can_post_messages")), "«%s», тури=%s, постга ҳуқуқ=%s" % (c.get("title"), c.get("type"), m.get("can_post_messages"))
        chk("канал + бот админ", chan)
    else:
        out.append(("канал", False, "TELEGRAM_CHANNEL_ID йўқ (ўқувчи аккаунти орқали ҳали яратилмаган)"))
    try:
        w = tg.call("getWebhookInfo")
        out.append(("webhook", not w.get("url"), "йўқ: бот long-polling'да ишлайди" if not w.get("url") else "ўрнатилган: polling'га халақит беради"))
    except TelegramError as e:
        out.append(("webhook", False, common.redact(e)[:100]))
    return out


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
        names = names or TOPICS
        made = create_topics(tg, int(env["TELEGRAM_GROUP_ID"]), names)
        return "done", "бот @%s, топиклар яратилди: %s" % (me.get("username"), ", ".join(made) or "аввалдан бор")
    except TelegramError as e:
        return "error", common.redact(e)


if __name__ == "__main__":
    s, n = run(None, wait_s=int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    print(s, "-", n)
    sys.exit(0 if s == "done" else 3 if s == "waiting_user" else 1)
