# -*- coding: utf-8 -*-
"""Telegram'ни ўқувчининг ЎЗ аккаунти орқали НОЛДАН яратиш (расмий MTProto API, Telethon).

Нега керак: Bot API канал, гуруҳ ва янги бот ЯРАТА ОЛМАЙДИ. Буларни фақат одам аккаунти қила олади.
Шунинг учун ўқувчи ЛОКАЛ хавфсиз ойнада (фақат ўз компьютерида, 127.0.0.1) Telegram'га кириб, розилик беради.
Телефон рақам, SMS-код ва 2-босқичли парол Claude'га, чатга ва GitHub'га ЮБОРИЛМАЙДИ — фақат Telegram'нинг ўзига.

  python setup/tg_account.py login        # хавфсиз ойна: api_id/api_hash, телефон, код, (парол) → сессия сақланади
  python setup/tg_account.py provision    # канал + форум-супергруппа + бот яратади, ботни админ қилади, ID'ларни .env га ёзади
  python setup/tg_account.py status       # сессия/яратилганлар (сирларсиз)

Нима ҲАЛИ қўлда: my.telegram.org'дан api_id/api_hash олиш (Telegram ҳар дастурчидан талаб қилади) — ойнада қадамма-қадам кўрсатилади.
"""
import html
import json
import os
import random
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / ".pylib"))
import common  # noqa: E402

ROOT = common.ROOT
SECRETS_DIR = ROOT / "real" / "secrets"
SESSION = SECRETS_DIR / "tg_user"                 # Telethon .session (сирли; real/ .gitignore'да)
PROV = SECRETS_DIR / "tg_provision.json"
TOKEN_RE = re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{30,}\b")


# ---------------------------------------------------------------- Telethon (ҳақиқий)
def _telethon():
    try:
        from telethon.sync import TelegramClient
        from telethon import functions, types, utils, errors
        return TelegramClient, functions, types, utils, errors
    except ImportError:
        return None


def ensure_telethon():
    """Расмий PyPI'дан қотирилган версия, фақат шу лойиҳа папкасига (setup/.pylib)."""
    if _telethon():
        return True
    import subprocess
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", str(Path(__file__).resolve().parent / ".pylib"), "telethon==1.46.0"],
                       capture_output=True, text=True, timeout=300)
    sys.path.insert(0, str(Path(__file__).resolve().parent / ".pylib"))
    return bool(_telethon())


class TelethonAdapter:
    """Provisioner талаб қиладиган кичик интерфейс: ҳақиқий Telegram'га расмий MTProto чақирувлари."""

    def __init__(self, client):
        TC, self.f, self.t, self.u, self.e = _telethon()
        self.c = client

    def me_id(self):
        return self.c.get_me().id

    def _created_chat(self, upd):
        chats = getattr(upd, "chats", None) or []
        return chats[0]

    def create_channel(self, title, about):                # КАНАЛ (broadcast)
        upd = self.c(self.f.channels.CreateChannelRequest(title=title[:128], about=about[:255], broadcast=True))
        return self.u.get_peer_id(self._created_chat(upd))

    def create_forum(self, title, about):                  # СУПЕРГРУППА + Forum Topics
        upd = self.c(self.f.channels.CreateChannelRequest(title=title[:128], about=about[:255], megagroup=True, forum=True))
        ch = self._created_chat(upd)
        if not getattr(ch, "forum", False):                # баъзи версияларда алоҳида ёқиш керак
            self.c(self.f.channels.ToggleForumRequest(channel=ch, enabled=True, tabs=False))
        return self.u.get_peer_id(ch)

    def new_bot(self, name, username):                     # @BotFather билан расмий суҳбат (одам аккаунтидан)
        import inspect

        def run(x):                                         # telethon.sync Conversation методлари баъзан coroutine қайтаради → кутамиз
            return self.c.loop.run_until_complete(x) if inspect.isawaitable(x) else x

        with self.c.conversation("BotFather", timeout=60, total_timeout=180) as cv:
            run(cv.send_message("/newbot")); run(cv.get_response())
            run(cv.send_message(name[:64])); r = run(cv.get_response())
            if "too many" in r.raw_text.lower():
                raise RuntimeError("BotFather: жуда кўп уриниш — бироз кутинг (одатда 1 соат)")
            run(cv.send_message(username)); r = run(cv.get_response())
            txt = r.raw_text
            m = TOKEN_RE.search(txt)
            if not m:
                if "taken" in txt.lower() or "invalid" in txt.lower():
                    return None, None                       # username банд: чақирувчи бошқасини синайди
                raise RuntimeError("BotFather кутилмаган жавоб берди")
            return username, m.group(0)

    def add_bot(self, chat_id, bot_username, channel):
        ent = self.c.get_entity(chat_id)
        bot = self.c.get_entity(bot_username)
        try:
            self.c(self.f.channels.InviteToChannelRequest(ent, [bot]))
        except Exception:
            pass                                           # канал/аллақачон аъзо: админ қилишга ўтамиз
        if channel:
            rights = self.t.ChatAdminRights(post_messages=True, edit_messages=True, delete_messages=True)
        else:
            rights = self.t.ChatAdminRights(manage_topics=True, delete_messages=True, pin_messages=True, invite_users=True, change_info=True)
        self.c(self.f.channels.EditAdminRequest(ent, bot, rights, rank="AI"))

    def link_discussion(self, channel_id, group_id):
        self.c(self.f.channels.SetDiscussionGroupRequest(broadcast=self.c.get_entity(channel_id), group=self.c.get_entity(group_id)))


# ---------------------------------------------------------------- яратиш мантиғи (адаптерга боғлиқ эмас → тестланади)
def slug(text):
    tr = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
          "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
          "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h"}
    s = "".join(tr.get(ch, ch) for ch in (text or "").lower())
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return (s or "company")[:12]


def _load(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(p, d):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass


def company_name():
    c = _load(ROOT / "config" / "company.json")
    return (c.get("company_name") or c.get("name") or "Компания").strip()


def provision(adapter, state_path=PROV, env_path=None, company=None, log=print):
    """Қадам-қадам яратади; ҳар қадамдан кейин сақлайди (узилса қолган жойидан давом этади, иккинчи марта яратмайди)."""
    env_path = env_path or (ROOT / ".env")
    company = company or company_name()
    st = _load(state_path)
    if not st.get("consent"):
        raise PermissionError("ўқувчи розилиги йўқ (хавфсиз ойнада «Розиман»)")
    if "owner" not in st:
        st["owner"] = adapter.me_id(); _save(state_path, st); log("✔ эга аниқланди (ID сақланди)")
    if "channel" not in st:
        st["channel"] = adapter.create_channel("%s | AI" % company, "%s — AI компания канали" % company); _save(state_path, st); log("✔ канал яратилди")
    if "group" not in st:
        st["group"] = adapter.create_forum("%s | AI жамоа" % company, "%s — AI агентлар жамоаси (топиклар)" % company); _save(state_path, st); log("✔ форум-супергруппа яратилди")
    if "bot_token" not in st:
        base = "moon_%s_%s" % (slug(company), secrets.token_hex(2))
        for _ in range(4):
            uname = (base[:26] + "_bot")
            u, t = adapter.new_bot("%s AI" % company, uname)
            if t:
                st["bot_username"], st["bot_token"] = u, t; break
            base = "moon_%s_%s" % (slug(company), secrets.token_hex(2))
        if "bot_token" not in st:
            raise RuntimeError("бот яратилмади (username банд/лимит)")
        _save(state_path, st); log("✔ бот яратилди: @%s" % st["bot_username"])
    if not st.get("admin_group"):
        adapter.add_bot(st["group"], st["bot_username"], channel=False); st["admin_group"] = True; _save(state_path, st); log("✔ бот гуруҳда админ (топикларни бошқара олади)")
    if not st.get("admin_channel"):
        adapter.add_bot(st["channel"], st["bot_username"], channel=True); st["admin_channel"] = True; _save(state_path, st); log("✔ бот каналда админ (пост ҳуқуқи билан)")
    if not st.get("linked"):
        try:
            adapter.link_discussion(st["channel"], st["group"]); st["linked"] = True; _save(state_path, st); log("✔ канал ва гуруҳ боғланди")
        except Exception as e:
            st["linked"] = False; log("⚠ канал↔гуруҳ боғлаш ўтказилди (%s)" % type(e).__name__)
    for k, v in (("TELEGRAM_BOT_TOKEN", st["bot_token"]), ("TELEGRAM_GROUP_ID", str(st["group"])),
                 ("TELEGRAM_OWNER_USER_ID", str(st["owner"])), ("TELEGRAM_CHANNEL_ID", str(st["channel"]))):
        common.set_env_value(Path(env_path), k, v)
    log("✔ ID ва калитлар .env га сақланди (қийматлар кўрсатилмайди)")
    return st


# ---------------------------------------------------------------- хавфсиз ЛОКАЛ ойна
PAGE = """<!doctype html><html lang="uz"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Office — Telegram'га хавфсиз кириш</title>
<style>body{font-family:system-ui,Segoe UI,sans-serif;background:#0f1430;color:#eef;max-width:560px;margin:30px auto;padding:0 16px}
.c{background:#1a2150;border-radius:14px;padding:18px;margin:14px 0}input{width:100%;padding:11px;margin:6px 0;border-radius:8px;border:0;font-size:16px}
button{background:#6c7bff;color:#fff;border:0;border-radius:10px;padding:12px 18px;font-size:16px;cursor:pointer;margin-top:8px}a{color:#9cf}small{color:#aab}.ok{color:#7f7}.er{color:#f88}</style>
<h2>🌙 Telegram'га хавфсиз кириш</h2>
<div class="c"><b>Бу ойна фақат сизнинг компьютерингизда ишлайди.</b> Телефон, код ва парол Claude'га, интернетдаги бошқа сайтга ёки GitHub'га юборилмайди — улар фақат Telegram'нинг ўзига боради.</div>
<div id="s1" class="c"><b>1-қадам.</b> Telegram бу дастурга рақамли «ўтиш гувоҳномаси» талаб қилади (бепул, 1 дақиқа):<br>
1) <a href="https://my.telegram.org" target="_blank" rel="noopener">my.telegram.org</a> га киринг → телефонингизни ёзинг → код келади → киринг.<br>
2) «API development tools» ни босинг → ном ва қисқа ном ёзиб «Create application».<br>
3) Чиққан <b>api_id</b> (рақам) ва <b>api_hash</b> ни пастга ёзинг.
<input id="api_id" placeholder="api_id (рақам)" inputmode="numeric"><input id="api_hash" placeholder="api_hash" autocomplete="off">
<input id="phone" placeholder="Телефон: +992901234567 (ёки +998…)" inputmode="tel">
<label><input type="checkbox" id="cons" style="width:auto"> Розиман: менинг аккаунтим орқали менинг каналим, гуруҳим ва ботим яратилади (улар фақат менга тегишли).</label><br>
<button onclick="go('start',{api_id:v('api_id'),api_hash:v('api_hash'),phone:v('phone'),consent:document.getElementById('cons').checked})">Код юбориш</button></div>
<div id="s2" class="c" style="display:none"><b>2-қадам.</b> Telegram иловасига келган кодни ёзинг:<input id="code" placeholder="Код" inputmode="numeric" autocomplete="off">
<button onclick="go('code',{code:v('code')})">Тасдиқлаш</button></div>
<div id="s3" class="c" style="display:none"><b>3-қадам.</b> Аккаунтингизда 2-босқичли парол бор. Уни ёзинг (фақат Telegram'га боради):<input id="pw" type="password" autocomplete="off">
<button onclick="go('password',{password:v('pw')})">Тасдиқлаш</button></div>
<div id="msg" class="c"><small>Тайёр бўлгач шу ерда ёзув чиқади.</small></div>
<script>const T=location.pathname.split('/')[1];function v(i){return document.getElementById(i).value.trim()}
async function go(a,b){const m=document.getElementById('msg');m.innerHTML='…';try{const r=await fetch('/'+T+'/api/'+a,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});const j=await r.json();
m.innerHTML='<span class="'+(j.ok?'ok':'er')+'">'+j.msg+'</span>';if(j.next){for(const i of ['s1','s2','s3'])document.getElementById(i).style.display=(i===j.next)?'block':'none';}if(j.done){for(const i of ['s1','s2','s3'])document.getElementById(i).style.display='none'}}catch(e){m.innerHTML='<span class="er">Алоқа узилди</span>'}}</script></html>"""


def _norm(v):
    """NFKC (тўлиқ кенгликдаги/арабча рақамлар → оддий), кўринмас ва бўш жой белгиларини олиб ташлайди."""
    import unicodedata
    s = unicodedata.normalize("NFKC", str(v if v is not None else ""))
    return "".join(ch for ch in s if not ch.isspace() and unicodedata.category(ch) not in ("Cf", "Cc"))


def _clean_id(v):
    return _norm(v)


def _clean_hash(v):
    return _norm(v).lower()


def _clean_phone(v):
    """+992 90 123-45-67, (90) 1234567, 00992.... «+» ва давлат коди ёзилмаса, ўйлаб топилмайди — рад этилади."""
    s = _norm(v)
    s = re.sub(r"[-().‐-―]", "", s)
    if s.startswith("00"):
        s = "+" + s[2:]
    elif s.isdigit():                                   # «+» ёзилмаган: фақат аниқ шаклдаги Ўзбекистон/Тожикистон/Қозоғистон рақамлари
        if len(s) == 12 and s[:3] in ("998", "992"):    # 998901234567, 992901234567
            s = "+" + s
        elif len(s) == 11 and s[0] == "7":              # 77012345678
            s = "+" + s
        elif len(s) == 11 and s[0] == "8":              # 87012345678 (Қозоғистон/Россия миллий шакли) → +7…
            s = "+7" + s[1:]
        elif len(s) == 10 and s[0] == "7":              # 7012345678 (Қозоғистон, 7XX…)
            s = "+7" + s
    return s


class LoginFlow:
    """Кириш босқичлари. client_factory(api_id, api_hash) → Telethon-га ўхшаш клиент (тестда сохта)."""

    def __init__(self, client_factory=None, session_path=SESSION, env_path=None, state_path=PROV):
        self.factory = client_factory or self._real_factory
        self.session_path, self.env_path, self.state_path = session_path, env_path or (ROOT / ".env"), state_path
        self.client = None
        self.phone = self.hash_ = self.api = None
        self.done = False

    def _real_factory(self, api_id, api_hash):
        TC = _telethon()[0]
        SECRETS_DIR.mkdir(parents=True, exist_ok=True)
        return TC(str(self.session_path), int(api_id), api_hash)

    def _errors(self):
        t = _telethon()
        return t[4] if t else None

    def start(self, d):
        if not d.get("consent"):
            return {"ok": False, "msg": "Розилик белгиси қўйилмаган."}
        api_id, api_hash, phone = _clean_id(d.get("api_id")), _clean_hash(d.get("api_hash")), _clean_phone(d.get("phone"))
        bad = []
        if not re.fullmatch(r"[0-9]{1,12}", api_id):
            bad.append("api_id (фақат рақам)")
        if not re.fullmatch(r"[0-9a-f]{32}", api_hash):
            bad.append("api_hash (32 та ҳарф/рақам)")
        if not re.fullmatch(r"\+[1-9][0-9]{6,14}", phone):
            bad.append("телефон (мас. +998 90 123 45 67, +992 90 123 45 67, +7 701 123 45 67)")
        elif phone[:4] in ("+998", "+992") and len(phone) != 13 or phone[:2] == "+7" and len(phone) != 12:
            bad.append("телефон узунлиги (+998/+992 дан кейин 9 рақам, +7 дан кейин 10 рақам)")
        if bad:
            return {"ok": False, "msg": "Нотўғри майдон: " + "; ".join(bad) + "."}      # қийматлар хабарга/логга ёзилмайди
        st = _load(self.state_path); st["consent"] = True; _save(self.state_path, st)
        self.client = self.factory(api_id, api_hash)
        self.client.connect()
        self.api, self.phone = (api_id, api_hash), phone
        if self.client.is_user_authorized():
            return self._finish()
        r = self.client.send_code_request(phone)
        self.hash_ = getattr(r, "phone_code_hash", None)
        return {"ok": True, "msg": "Код Telegram иловангизга юборилди.", "next": "s2"}

    def code(self, d):
        E = self._errors()
        try:
            self.client.sign_in(self.phone, str(d.get("code", "")).strip(), phone_code_hash=self.hash_)
        except Exception as e:
            if E and isinstance(e, E.SessionPasswordNeededError) or type(e).__name__ == "SessionPasswordNeededError":
                return {"ok": True, "msg": "2-босқичли парол керак.", "next": "s3"}
            return {"ok": False, "msg": "Код нотўғри ёки эскирган (%s). Қайта уриниб кўринг." % type(e).__name__}
        return self._finish()

    def password(self, d):
        try:
            self.client.sign_in(password=str(d.get("password", "")))
        except Exception as e:
            return {"ok": False, "msg": "Парол нотўғри (%s)." % type(e).__name__}
        return self._finish()

    def _finish(self):
        common.set_env_value(Path(self.env_path), "TELEGRAM_API_ID", self.api[0])
        common.set_env_value(Path(self.env_path), "TELEGRAM_API_HASH", self.api[1])
        try:
            os.chmod(str(self.session_path) + ".session", 0o600)
        except Exception:
            pass
        self.client.disconnect()
        self.done = True
        return {"ok": True, "done": True, "msg": "✅ Кирдингиз. Бу ойнани ёпишингиз мумкин — қолганини Claude ўзи қилади."}


def serve(flow, wait_s=900, open_browser=True, port=0):
    token = secrets.token_urlsafe(16)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _host_ok(self):
            return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost")      # DNS-rebinding'дан ҳимоя

        def do_GET(self):
            if not self._host_ok() or urlparse(self.path).path.strip("/") != token:
                self.send_response(404); self.end_headers(); return
            b = PAGE.encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def do_POST(self):
            parts = urlparse(self.path).path.strip("/").split("/")
            if not self._host_ok() or len(parts) != 3 or parts[0] != token or parts[1] != "api" or parts[2] not in ("start", "code", "password"):
                self.send_response(404); self.end_headers(); return
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                out = getattr(flow, parts[2])(d)
            except Exception as e:
                out = {"ok": False, "msg": "Хато: %s" % type(e).__name__}
            b = json.dumps(out, ensure_ascii=False).encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    srv = HTTPServer(("127.0.0.1", port), H)
    url = "http://127.0.0.1:%d/%s" % (srv.server_port, token)
    print("Хавфсиз кириш ойнаси (фақат шу компьютерда): " + url, flush=True)
    try:                                                # Claude/бошқа жараён ойнани очиб бера олсин (фақат локал файл, 127.0.0.1)
        SECRETS_DIR.mkdir(parents=True, exist_ok=True)
        (SECRETS_DIR / ".login_url").write_text(url, encoding="utf-8")
    except Exception:
        pass
    if open_browser:
        try:
            import webbrowser; webbrowser.open(url)
        except Exception:
            pass
    srv.timeout = 1
    end = time.time() + wait_s
    while not flow.done and time.time() < end:
        srv.handle_request()
    srv.server_close()
    try:
        (SECRETS_DIR / ".login_url").unlink()
    except Exception:
        pass
    return flow.done


# ---------------------------------------------------------------- CLI
def has_session():
    return Path(str(SESSION) + ".session").exists()


def cmd_login(wait_s=900):
    if not ensure_telethon():
        print("Telethon ўрнатилмади"); return 1
    return 0 if serve(LoginFlow(), wait_s=wait_s) else 3


def cmd_provision():
    if not ensure_telethon():
        print("Telethon ўрнатилмади"); return 1
    if not has_session():
        print("Аввал: python setup/tg_account.py login"); return 3
    env = common.all_env()
    TC = _telethon()[0]
    c = TC(str(SESSION), int(env["TELEGRAM_API_ID"]), env["TELEGRAM_API_HASH"])
    c.connect()
    try:
        if not c.is_user_authorized():
            print("Сессия эскирган: python setup/tg_account.py login"); return 3
        provision(TelethonAdapter(c))
    finally:
        c.disconnect()
    return 0


def status():
    st = _load(PROV)
    return {"session": has_session(), "consent": bool(st.get("consent")), **{k: bool(st.get(k)) for k in ("owner", "channel", "group", "bot_token", "admin_group", "admin_channel", "linked")}}


def main(argv=None):
    a = list(argv if argv is not None else sys.argv[1:])
    cmd = a[0] if a else "status"
    if cmd == "login":
        return cmd_login()
    if cmd == "provision":
        return cmd_provision()
    print(json.dumps(status(), ensure_ascii=False)); return 0


if __name__ == "__main__":
    sys.exit(main())
