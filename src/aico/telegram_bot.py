# -*- coding: utf-8 -*-
"""AI Office: Telegram бошқарув боти (фақат шахсий гуруҳ).

Қоидалар (кодда мажбурий):
- Фақат .env даги TELEGRAM_GROUP_ID гуруҳидан ва TELEGRAM_OWNER_USER_ID эгасидан буйруқ қабул қилинади; бошқалар жимгина рад этилади.
- Хабар фақат шу гуруҳга юборилади. Ижтимоий тармоқларга жойлаш, мижозга хабар юбориш КОДДА ЙЎҚ.
- Видео/карусель/Stories гуруҳга фақат КЎРСАТИШ учун юборилади; «Тасдиқ» тугмаси фақат қарорни ёзади (жойламайди).
- Токен фақат .env дан; логга чиқмайди. Битта нусха: қулф файли (иккита дастур бир ботни ўқимайди).
"""
import json
import os
import re
import sys
import time

from . import brand
from .telegram_api import ROOT, Telegram, TelegramError, load_env

STATE_DIR = os.path.join(ROOT, "real", "workspace", "telegram")
LOCK = os.path.join(STATE_DIR, "bot.lock")

# Агент -> (номи, топик номи сўзлари, вазифа калит илдизлари).
# Матн лотинга транслитерация қилинади (кирилл/лотин ўзбек, рус, тожик, инглиз бир хил тушунилади).
AGENTS = {
    "ceo":       ("AI CEO",       ["ceo", "direktor", "director", "директор", "бошқарув", "boshqaruv"], []),
    "ready":     ("Тайёр ишлар",  ["tayyor", "тайёр", "готов", "ready", "done"], []),
    "creator":   ("AI Creator",   ["creator", "креатор", "kreator", "контент", "kontent"],
                  ["video", "reel", "ril", "karusel", "storis", "stories", "enari", "ovoz", "golos", "voice", "rasm", "foto", "photo",
                   "roli", "montaj", "animats", "multfilm", "cartoon", "infograf", "karuse", "ssenar"]),
    "sales":     ("AI Sales",     ["sales", "sotuv", "сотув", "савдо", "продаж", "лид", "lead"],
                  ["sotuv", "sotish", "prodaj", "sales", "lid", "lead", "mijoz", "klient", "client", "ariza", "zayavk", "narx",
                   "tsena", "price", "buyurtma", "zakaz", "follow", "savdo", "mijozlar"]),
    "marketing": ("AI Marketing", ["marketing", "маркетинг", "smm"],
                  ["marketing", "reklam", "post", "kontent", "content", "strategi", "target", "auditor", "smm", "reklama", "publik"]),
    "curator":   ("AI Curator",   ["curator", "куратор", "kurator", "ўқувчи", "oquvchi"],
                  ["kurator", "curator", "quvchi", "uchenik", "student", "dars", "urok", "lesson", "uy ish", "domashn", "kurs", "kursant", "talaba"]),
    "finance":   ("AI Finance",   ["finance", "молия", "moliya", "финанс"],
                  ["moliy", "finans", "finance", "xarajat", "harajat", "daromad", "budjet", "byudjet", "budget", "tolov", "oplat",
                   "rasxod", "dohod", "expense", "income", "hisob", "xarid", "pul "]),
    "seo":       ("AI SEO",       ["seo", "сео"],
                  ["seo", "kalit soz", "keyword", "google", "yandex", "qidiruv", "sayt optim"]),
    "it":        ("AI IT",        ["it", "ит", "техник"], []),
    "qa":        ("AI QA",        ["qa", "кьюэй", "тест", "sifat", "сифат"], []),
    "learning":  ("AI Learning",  ["learning", "ўрганиш", "organish", "таълим", "обучение"],
                  ["organ", "trend", "tendens", "izuch", "uchit", "learn", "research", "tadqiqot", "issledov", "tahlil", "analiz", "analys", "organish"]),
}
ROUTE_ORDER = ["creator", "seo", "sales", "marketing", "curator", "finance", "learning"]

_TR = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k",
       "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
       "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ў": "o", "қ": "q", "ғ": "g",
       "ҳ": "h", "ҷ": "j", "ӣ": "i", "ӯ": "u", "ҳ": "h", "ң": "n"}


def norm(text):
    """кирилл/лотин/рус/тожик матнни ягона лотин шаклга келтиради (калит сўзлар учун)."""
    t = "".join(_TR.get(ch, ch) for ch in (text or "").lower())
    for q in ("'", "ʻ", "ʼ", "’", "`", "‘"):
        t = t.replace(q, "")
    return t


# тасдиқ талаб қиладиган ҳаракатлар: жойлаш, мижозга ёзиш, пул сарфлаш (илдизлар, норм. шаклда)
APPROVAL = {
    "post": ["joyla", "postqil", "post qil", "opublik", "publish", "post this", "elon qil", "yuklab qo", "otpravit post", "razmest", "vylozh", "nashr"],
    "customer": ["mijozga yoz", "mijozlarga yoz", "mijozga yubor", "klientu", "klientam", "otprav", "send to client", "send message to", "xabar yubor", "dm yubor", "dm ga yoz", "yozib yubor"],
    "money": ["reklama byudjet", "reklamaga", "tolov qil", "tolab ber", "oplat", "potrat", "spend", "pay for", "sotib ol", "kupi", "buy ", "xarid qil", "pul sarfla", "pul tashla", "boost", "targetga"],
}


def needs_approval(text):
    n = norm(text)
    for kind, words in APPROVAL.items():
        if any(w in n for w in words):
            return kind
    return None


# ====================================================================== AI Creator (ҳақиқий бажарувчи)
OUT_DIR = os.path.join(ROOT, "real", "content", "out")
INBOX = os.path.join(STATE_DIR, "inbox")
INSTAGRAM_STATUS_FILE = os.path.join(STATE_DIR, "instagram_status.json")


def probe_video(path):
    """ffprobe орқали видеони текширади: ўлчам, давомийлик, кодек, овоз, 9:16."""
    import subprocess
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,size",
                        "-of", "json", path], capture_output=True, text=True, encoding="utf-8")
    info = json.loads(r.stdout or "{}")
    v = next((x for x in info.get("streams", []) if x.get("codec_type") == "video"), None)
    a = next((x for x in info.get("streams", []) if x.get("codec_type") == "audio"), None)
    if not v:
        return {"ok": False, "error": "видео оқими топилмади"}
    dur = float(info.get("format", {}).get("duration") or 0)
    w, h = int(v.get("width", 0)), int(v.get("height", 0))
    return {"ok": True, "w": w, "h": h, "dur": dur, "codec": v.get("codec_name"), "audio": bool(a), "mb": int(info.get("format", {}).get("size", 0)) / 1048576,
            "vertical_9x16": abs(w / h - 9 / 16) < 0.02 if h else False}


def instagram_ready():
    """Instagram'га ҳақиқий жойлаш уланганми? Ҳозирча йўқ: файл орқали аниқланади (текширув натижаси)."""
    try:
        st = json.load(open(INSTAGRAM_STATUS_FILE, encoding="utf-8"))
        return bool(st.get("can_publish")), st
    except Exception:
        return False, {"can_publish": False, "note": "уланиш текширилмаган"}


def creator_copy(topic_hint, probe=None, timeout=180):
    """AI Creator: ҳук, изоҳ ва ҳештегни ўзи ёзади (Claude Code обунаси орқали; асбобсиз, тармоққа чиқмайди, пулсиз).
    Қоидалар: ўзбекча кирилл, 'сиз', дўстона; даромад/натижа ваъда қилинмайди; ҳақиқатга зид даъво йўқ."""
    import subprocess
    from .llm import find_claude
    claude = find_claude()
    if not claude:
        return {"ok": False, "error": "Claude CLI топилмади"}
    system = ("Сен " + brand.COMPANY + " (" + brand.DESCRIPTION + ")" " учун Instagram Reels матнини ёзадиган AI Creator'сан. "
              "Фақат ўзбек тилида (кирилл), 'сиз' деб мурожаат қил, дўстона ва содда услуб. "
              "ҚАТЪИЙ ҚОИДАЛАР: даромад, пул ёки натижани ваъда қилма; ёлғон ёки текширилмаган даъво ёзма; нарх ёзма; мижозга шахсий хабар ёзма; "
              "видео мазмунини ўзинг тўқима: фақат берилган мавзудан фойдалан, мавзу бўлмаса, умумий бренд матни ёз. "
              "Жавобни ФАҚАТ JSON қилиб бер: {\"hook\": \"биринчи 2 сония учун 5-9 сўзли кучли ҳук\", "
              "\"caption\": \"ҳук билан бошланадиган 2-4 қатор изоҳ, охирида табиий CTA\", \"hashtags\": [\"5-8 та ҳештег, # билан\"]}")
    user = "Мавзу/изоҳ: %s\nВидео: %s" % (topic_hint or "(мавзу берилмаган: умумий AI ва бизнес бренд матни)",
                                         ("%.0f сония, вертикал" % probe["dur"]) if probe and probe.get("ok") else "маълумот йўқ")
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")}
    try:
        r = subprocess.run([claude, "-p", "--output-format", "json", "--model", "sonnet", "--system-prompt", system, "--tools", "",
                            "--no-session-persistence", "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", ""],
                           input=user, capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env, cwd=STATE_DIR)
        data = json.loads(r.stdout)
        txt = data.get("result", "")
        m = re.search(r"\{.*\}", txt, re.S)
        j = json.loads(m.group(0))
        tags = [t if t.startswith("#") else "#" + t for t in j.get("hashtags", [])][:8]
        return {"ok": True, "hook": j["hook"].strip(), "caption": j["caption"].strip(), "hashtags": tags}
    except Exception as e:
        return {"ok": False, "error": str(e)[:150]}


# ====================================================================== AI Creator: видеони тўлиқ ўзи яратади
REMOTION_DIR = os.path.join(ROOT, "creator", "remotion")
AUTO_DIR = os.path.join(STATE_DIR, "auto")


def _claude_json(system, user, timeout=240):
    import subprocess
    from .llm import find_claude
    claude = find_claude()
    if not claude:
        raise TelegramError("Claude CLI топилмади")
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")}
    os.makedirs(STATE_DIR, exist_ok=True)
    r = subprocess.run([claude, "-p", "--output-format", "json", "--model", "sonnet", "--system-prompt", system, "--tools", "",
                        "--no-session-persistence", "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", ""],
                       input=user, capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env, cwd=STATE_DIR)
    data = json.loads(r.stdout)
    m = re.search(r"\{.*\}", data.get("result", ""), re.S)
    return json.loads(m.group(0))


def plan_video(topic, feedback=None, prev=None):
    """AI Creator ссенарийси: ҳук + 3 фикр + CTA + изоҳ + ҳештег (Claude обунаси, пулсиз)."""
    system = ("Сен " + brand.COMPANY + " (" + brand.DESCRIPTION + ")" " учун 15 сонияли Instagram Reels сценарийсини ёзадиган AI Creator'сан. "
              "Фақат ўзбек тили (кирилл), 'сиз' деб мурожаат, дўстона ва содда. "
              "ҚОИДАЛАР: даромад, пул, аниқ натижа ёки нарх ВАЪДА ҚИЛМА; ёлғон ёки текширилмаган даъво ёзма; мижозга шахсий хабар ёзма. "
              "Матнлар жуда қисқа бўлсин (экранда ўқилади). "
              "Жавобни ФАҚАТ JSON қилиб бер: {\"hook\": \"4-8 сўзли кучли ҳук (савол ёки қизиқтирувчи гап)\", "
              "\"points\": [{\"title\": \"1-2 сўз\", \"text\": \"3-7 сўзли фойдали фикр\"}, ...айнан 3 та...], "
              "\"cta\": \"3-6 сўзли табиий чақириқ (сотувсиз)\", "
              "\"caption\": \"ҳук билан бошланадиган 2-4 қатор Instagram изоҳи\", \"hashtags\": [\"5-8 та # билан\"]}")
    user = "Мавзу: %s\n" % (topic or "AI ва кундалик ҳаёт")
    if prev:
        user += "Олдинги вариант: %s\nЭга фикри (шунга кўра ТУЗАТ): %s\n" % (json.dumps({k: prev[k] for k in ("hook", "points", "cta")}, ensure_ascii=False), feedback)
    j = _claude_json(system, user)
    pts = [{"title": str(x.get("title", ""))[:30], "text": str(x.get("text", ""))[:90]} for x in j.get("points", [])][:3]
    if len(pts) < 3 or not j.get("hook"):
        raise TelegramError("сценарий тўлиқ эмас")
    tags = [t if t.startswith("#") else "#" + t for t in j.get("hashtags", [])][:8]
    return {"hook": j["hook"].strip()[:90], "points": pts, "cta": str(j.get("cta", "Ўрганишни бошланг")).strip()[:60],
            "caption": str(j.get("caption", "")).strip()[:900], "hashtags": tags}


def render_video(plan, out_path):
    """Remotion (локал, пулсиз) + FFmpeg товуш қатлами (синтез мусиқа ва 'whoosh'). Овоз ёзуви ЙЎҚ (пуллик хизмат ишлатилмайди)."""
    import subprocess, shutil, tempfile
    os.makedirs(AUTO_DIR, exist_ok=True)
    props = os.path.join(AUTO_DIR, "props.json")
    json.dump({"hook": plan["hook"], "points": plan["points"], "cta": plan["cta"], "brand": brand.COMPANY}, open(props, "w", encoding="utf-8"), ensure_ascii=False)
    silent = os.path.join(AUTO_DIR, "silent.mp4")
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    r = None
    for attempt in range(2):          # рендер браузери баъзан «Getting composition»да қотади: 5 дақиқадан кейин шохобчани ўлдириб, 1 марта қайта уринамиз
        proc = subprocess.Popen([npx, "remotion", "render", "src/index.ts", "AutoReel", silent, "--props=" + props, "--concurrency=2"],
                                cwd=REMOTION_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        try:
            out, err = proc.communicate(timeout=300)
            r = subprocess.CompletedProcess(proc.args, proc.returncode, out, err)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.kill()
            proc.communicate()
            r = subprocess.CompletedProcess(proc.args, 1, "", "рендер 300 с ичида тугамади (қотиб қолди)")
            continue
        if r.returncode == 0 and os.path.exists(silent):
            break
    if r.returncode != 0 or not os.path.exists(silent):
        raise TelegramError("Remotion хатоси: " + (r.stderr or r.stdout)[-200:])
    cuts = [3.55, 6.45, 9.35, 12.15]
    gate = "+".join("between(t,%.2f,%.2f)" % (c, c + 0.4) for c in cuts)
    fc = ("[1:a][2:a][3:a]amix=inputs=3:normalize=0,volume=0.45,tremolo=f=0.35:d=0.35[pad];"
          "[4:a]highpass=f=1800,volume='0.16*(%s)':eval=frame[wh];"
          "[pad][wh]amix=inputs=2:normalize=0,afade=t=in:d=0.8,afade=t=out:st=13.6:d=1.4[a]" % gate)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", silent,
           "-f", "lavfi", "-t", "15", "-i", "sine=f=196", "-f", "lavfi", "-t", "15", "-i", "sine=f=247",
           "-f", "lavfi", "-t", "15", "-i", "sine=f=294", "-f", "lavfi", "-t", "15", "-i", "anoisesrc=c=pink:a=0.5",
           "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", out_path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=120)
    if r.returncode != 0:
        raise TelegramError("FFmpeg хатоси: " + r.stderr[-200:])
    return out_path


def library():
    items = []
    if os.path.isdir(OUT_DIR):
        for fn in sorted(os.listdir(OUT_DIR)):
            if fn.lower().endswith(".mp4"):
                items.append(fn)
    return items


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class MoonBot:
    def __init__(self, tg=None):
        os.makedirs(STATE_DIR, exist_ok=True)
        self.tg = tg or Telegram()
        if not self.tg.group_id or not self.tg.owner_id:
            raise TelegramError("TELEGRAM_GROUP_ID ва TELEGRAM_OWNER_USER_ID .env да бўлиши шарт")
        self.group = int(self.tg.group_id)
        self.owner = int(self.tg.owner_id)
        self.sp = os.path.join(STATE_DIR, "state.json")
        self.state = {"offset": 0, "topics": {}}
        if os.path.exists(self.sp):
            self.state = json.load(open(self.sp, encoding="utf-8"))
        self.rejected = 0
        self.channel_sender = None          # testda soxta yuboruvchi

    # ---------------------------------------------------------------- сақлаш
    def save(self):
        tmp = self.sp + ".tmp"
        json.dump(self.state, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, self.sp)

    def reload_keys(self, *ks):
        try:
            d = json.load(open(self.sp, encoding="utf-8"))
        except Exception:
            return
        for k in ks:
            if k in d:
                self.state[k] = d[k]

    def save_keys(self, *ks):
        """Бошқа жараён (CLI) ва бот бир-бирининг offset'ини бузмаслиги учун: фақат кўрсатилган калитлар ёзилади."""
        try:
            d = json.load(open(self.sp, encoding="utf-8"))
        except Exception:
            d = dict(self.state)
        for k in ks:
            d[k] = self.state.get(k)
        tmp = self.sp + ".tmp%d" % os.getpid()
        json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, self.sp)

    def log(self, kind, **kw):
        kw.update(ts=_now(), kind=kind)
        with open(os.path.join(STATE_DIR, "log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(kw, ensure_ascii=False) + "\n")

    # ---------------------------------------------------------------- юбориш (ФАҚАТ шу гуруҳга)
    def send(self, text, thread=None, buttons=None):
        p = {"chat_id": self.group, "text": text[:3900], "disable_web_page_preview": True}
        if thread:
            p["message_thread_id"] = int(thread)
        if buttons:
            p["reply_markup"] = {"inline_keyboard": buttons}
        return self.tg.call("sendMessage", p)

    def topic_of_agent(self, agent):
        for tid, t in self.state["topics"].items():
            if t.get("agent") == agent:
                return int(tid)
        return None

    def report(self, agent, text):
        """Агент ҳисоботи: ўз топигига; топик боғланмаган бўлса — умумий (CEO) топикка/асосий чатга."""
        tid = self.topic_of_agent(agent) or self.topic_of_agent("ceo")
        return self.send(text, tid)

    # ---------------------------------------------------------------- топикларни аниқлаш
    @staticmethod
    def guess_agent(name):
        low = (name or "").lower()
        for key in ["ready", "creator", "marketing", "seo", "sales", "curator", "finance", "learning", "ceo"]:
            if any(w in low or w in norm(low) for w in AGENTS[key][1]):
                return key
        if low.strip() in ("it", "ит"):
            return "it"
        if low.strip() in ("qa", "кьюэй"):
            return "qa"
        return None

    def learn_topic(self, m):
        tid = m.get("message_thread_id")
        if not tid:
            return
        name = ((m.get("reply_to_message") or {}).get("forum_topic_created") or {}).get("name") \
            or (m.get("forum_topic_created") or {}).get("name") or (m.get("forum_topic_edited") or {}).get("name")
        t = self.state["topics"].setdefault(str(tid), {"name": None, "agent": None})
        if name and t["name"] != name:
            t["name"] = name
        if t["name"] and not t["agent"]:
            t["agent"] = self.guess_agent(t["name"])
        self.save()

    # ---------------------------------------------------------------- вазифани тақсимлаш (AI CEO)
    def route(self, text):
        n = norm(text)
        for key in ROUTE_ORDER:
            if any(w in n for w in AGENTS[key][2]):
                return key
        return "ceo"

    def new_task(self, text, thread):
        agent = self.route(text)
        need = needs_approval(text)
        path = os.path.join(STATE_DIR, "tasks.jsonl")
        n = sum(1 for _ in open(path, encoding="utf-8")) + 1 if os.path.exists(path) else 1
        task = {"id": "TG-%03d" % n, "ts": _now(), "text": text, "agent": agent, "from_topic": thread,
                "status": "awaiting_approval" if need else "routed", "approval_kind": need, "executed": False}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(task, ensure_ascii=False) + "\n")
        self.log("task", id=task["id"], agent=agent, approval=need)
        name = AGENTS[agent][0]
        lv = self.state.get("last_video")
        if need == "post" and lv and time.time() - lv["ts"] < 1800 and "video" in norm(text):
            task["file"] = lv["path"]
            task["video_task"] = lv.get("task")
            self.send("🔗 %s: «шу видео» = %s (охирги юборилган видео). AI CEO → AI Creator." % (task["id"], lv.get("task")), thread)
            return self.report_creator(task, lv["probe"], text, thread) or task
        if not need and agent == "creator" and self.wants_video(text):
            self.send("📥 %s қабул қилинди. AI CEO → AI Creator: видео яратиш." % task["id"], thread)
            self.make_video_async(task["id"], text, thread)
            return task
        if need:
            what = {"post": "ижтимоий тармоққа жойлаш", "customer": "мижозга хабар юбориш", "money": "пул сарфлаш"}[need]
            self.send("⛔ %s: «%s» — бу %s билан боғлиқ.\nТасдиқингизсиз ҳеч нарса қилинмайди. Тақсимланиши: %s." % (task["id"], text[:200], what, name),
                      thread, [[{"text": "✅ Тасдиқлайман", "callback_data": "ok:" + task["id"]},
                                {"text": "❌ Рад этаман", "callback_data": "no:" + task["id"]}]])
            return task
        self.send("📥 %s қабул қилинди.\nAI CEO тақсимлади → %s.\nҲолат: режалаштирилди. Ҳеч нарса жойланмайди ва ҳеч кимга юборилмайди." % (task["id"], name), thread)
        dest = self.topic_of_agent(agent)
        if dest and dest != thread:
            self.send("🆕 %s: янги вазифа\n«%s»\nМанба: AI CEO. Бажариш бошланмаган (тақсимлаш босқичи)." % (task["id"], text[:300]), dest)
        ready = self.topic_of_agent("ready")
        if ready:
            self.send("📋 %s — якуний ҳолат: %s га тақсимланди, бажарилиши кутилмоқда. Тайёр натижа шу топикда кўрсатилади." % (task["id"], name), ready)
        return task

    # ---------------------------------------------------------------- хабарни қайта ишлаш
    def handle(self, u):
        cb = u.get("callback_query")
        if cb:
            return self.handle_callback(cb)
        m = u.get("message") or u.get("edited_message")
        if not m:
            return
        chat, frm = m.get("chat", {}), m.get("from", {})
        if chat.get("id") != self.group or frm.get("id") != self.owner:
            self.rejected += 1
            self.log("rejected", chat=chat.get("id"), user=frm.get("id"))
            return
        self.learn_topic(m)
        thread = m.get("message_thread_id")
        if m.get("video") or m.get("animation") or (m.get("document") or {}).get("mime_type", "").startswith("video"):
            return self.handle_video(m, thread)
        text = (m.get("text") or "").strip()
        if not text:
            if m.get("voice") or m.get("audio"):
                self.log("voice_received")
                from . import voice_in
                v = m.get("voice") or m.get("audio")
                text = None
                if voice_in.available() and (v.get("file_size") or 0) < 20 * 1048576:
                    try:
                        text = voice_in.transcribe(self.download(v["file_id"], "voice.ogg"))
                    except Exception:
                        text = None
                if not text:
                    self.send("🎙 Овозли хабар қабул қилинди, лекин матнга айлантириб бўлмади (локал faster-whisper ўрнатилмаган ёки овоз тушунарсиз). Матн кўринишида ёзинг.", thread)
                    return
                self.send("🎙 Овоздан матн: «%s»" % text[:300], thread)
            else:
                return
        text = re.sub(r"@\w*bot\b", "", text).strip()
        cmd = text.split()[0].lower() if text.startswith("/") else None
        if cmd in ("/start", "/yordam", "/help"):
            return self.send("AI Office бошқарув боти.\nВазифани Direktor топигига оддий тилда ёзинг (ўзбекча кирилл/лотин, русча, тожикча, инглизча): AI CEO уни тегишли агентга беради.\n"
                             "Хизмат буйруқлари: /holat, /topiklar, /bog <агент>, /diagnostika (AI IT), /qa (AI QA)", thread)
        if cmd == "/holat":
            return self.status(thread)
        if cmd == "/topiklar":
            return self.list_topics(thread)
        if cmd == "/bog":
            return self.bind(text, thread)
        if cmd == "/videolar":
            return self.list_library(thread)
        if cmd == "/korsat":
            return self.show_library_item(text, thread)
        if cmd in ("/diagnostika", "/it"):
            return self.ops_async("it", thread)
        if cmd in ("/qa", "/sifat"):
            return self.ops_async("qa", thread)
        if cmd == "/test":
            return self.new_task("ТЕСТ: синов вазифаси", thread)
        if cmd:
            return self.send("Номаълум буйруқ. Вазифани оддий тилда ёзинг.", thread)
        self.reload_keys("pending_feedback", "videos")
        pf = self.state.get("pending_feedback")
        if pf and not text.startswith("/"):
            self.state["pending_feedback"] = None
            self.save_keys("pending_feedback")
            self.send("📝 Фикрингиз қабул қилинди, AI Creator қайта ишлаяпти: «%s»" % text[:200], thread)
            return self.make_video_async(pf["task"], None, thread, feedback=text)
        t = self.state["topics"].get(str(thread or 0), {})
        if t.get("agent") in ("it", "qa"):
            return self.ops_async(t["agent"], thread)
        if t.get("agent") != "ceo":
            return self.send("Вазифаларни Direktor топигига ёзинг: уни AI CEO қабул қилади.", thread)
        if self.ceo_chat_enabled():
            if self.ceo_conversation(text, thread, m.get("message_id")):
                return
        if not needs_approval(text):
            try:                                   # ҳақиқий бажарилиш: панелдаги Office (CEO → Marketing → Creator)
                from . import office_notify
                tk = office_notify.submit_to_panel(text, thread, ref="tg:%s" % m.get("message_id"))
                return self.send("📥 %s қабул қилинди → AI CEO. Занжир: CEO → Marketing → Creator (2–4 дақиқа). Натижа шу ерга келади; ҳеч нарса жойланмайди." % tk["id"], thread)
            except Exception as e:
                self.log("office_unreachable", err=self.tg._redact(e)[:120])
                self.send("⚠️ Панел жавоб бермади (компьютерда ишламаяпти). Вазифа бажарилмайди, фақат қайд этилди. Панелни ишга туширинг.", thread)
        self.new_task(text, thread)


    # ---------------------------------------------------------------- AI CEO: суҳбат (Claude) + агентларга топшириш
    def ceo_chat_enabled(self):
        return os.environ.get("AICO_CEO_CHAT", "1") != "0"

    def ceo_conversation(self, text, thread, msg_id=None, caller=None):
        """True — суҳбат жавоби юборилди (эски йўналтириш керак эмас). False — Claude ишламади, эски йўл ишлайди."""
        from . import ceo_chat
        company = None
        try:
            company = json.load(open(os.path.join(ROOT, "config", "company.json"), encoding="utf-8")).get("company_name")
        except Exception:
            pass
        res = ceo_chat.chat(text, company, caller=caller)
        self.log("ceo_chat", ok=bool(res), delegate=(res or {}).get("delegate", {}) and res["delegate"]["agent"] if res and res.get("delegate") else None)
        if not res:
            return False
        self.send("🧠 " + res["reply"], thread)
        if res.get("video"):
            self.propose_style(res["video"]["style"], res["video"]["topic"] or text, thread)
        if res.get("plan_days"):
            self.make_plan(text, res["plan_days"], thread, caller=caller)
        dg = res.get("delegate")
        if dg:
            task_text = dg["task"]
            # tashqi harakat (joylash/mijoz/pul) — kodda majburiy tasdiq: new_task tugma chiqaradi
            if needs_approval(task_text) or needs_approval(text):
                self.new_task(task_text, thread)
            elif dg["agent"] == "creator" and self.wants_video(task_text):
                self.new_task(task_text, thread)
            else:
                self.delegate_to_agent(dg["agent"], task_text, thread, msg_id)
        return True

    # ---------------------------------------------------------------- video uslubi: taklif -> tasdiq -> render -> ko'rik -> rejalashtirish
    def propose_style(self, style, topic, thread, extra=None):
        from . import video_styles as vs
        info = vs.STYLES[style]
        self.reload_keys("pending_styles")
        pend = self.state.setdefault("pending_styles", {})
        sid = "S%d" % (int(time.time()) % 100000)
        pend[sid] = {"style": style, "topic": topic[:200], "ts": time.time(), "extra": extra or {}}
        self.save_keys("pending_styles")
        pal = vs.palette_for(style) if style in ("cartoon", "3d") else None
        txt = "🎨 Uslub: %s\nMavzu: %s\n9:16, ~15 soniya, musiqa va effektlar." % (info["name"], topic[:150])
        if pal:
            txt += "\nRanglar: %s" % ", ".join(pal.values())
        if info.get("note"):
            txt += "\nℹ️ " + info["note"]
        if info["paid"]:
            txt += "\n💳 Bu uslub PULLIK generativ xizmat talab qiladi. Bot buni o'zi qila olmaydi: narx ko'rsatilib, siz rozi bo'lganingizdan keyin Claude orqali alohida tayyorlanadi."
        btn = [[{"text": "✅ Shu uslubda tayyorla", "callback_data": "st_ok:" + sid}, {"text": "❌ Yo'q", "callback_data": "st_no:" + sid}]]
        return self.send(txt, thread, btn)

    def style_callback(self, cb, data):
        from . import video_styles as vs
        th = (cb.get("message") or {}).get("message_thread_id")
        try:
            self.tg.call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Qabul qilindi"})
        except TelegramError:
            pass
        self.reload_keys("pending_styles")
        pend = self.state.get("pending_styles", {})
        sid = data[6:]
        rec = pend.pop(sid, None)
        self.save_keys("pending_styles")
        if not rec:
            return self.send("Bu uslub taklifi eskirgan yoki allaqachon hal qilingan.", th)
        if data.startswith("st_no:"):
            return self.send("Yaxshi, uslubni o'zgartiramiz. Qanday uslub xohlaysiz? (multfilm, 3D, motion-grafika, realistik yoki namuna video yuboring)", th)
        st = rec["style"]
        if vs.STYLES[st]["paid"]:
            vs.update(style=st)
            return self.send("📝 Realistik uslub profilingizga yozildi. Generativ xizmat narxini ko'rsatib, sizdan alohida rozilik so'rayman; hech narsa sarflanmadi.", th)
        vs.update(style=st)
        if rec.get("extra", {}).get("palette"):
            vs.update(palette=rec["extra"]["palette"])
        vs.add_approved(st, rec["topic"])
        n = sum(1 for k in self.state.get("videos", {}) if k.startswith("TG-V")) + 1
        tid = "TG-V%03d" % n
        self.reload_keys("videos")
        self.state.setdefault("videos", {})[tid] = {"topic": rec["topic"], "version": 0, "plan": None, "style": st}
        self.save_keys("videos")
        self.send("🎬 %s: %s uslubida tayyorlayapman (2–4 daqiqa). Tayyor bo'lgach shu yerda ko'rasiz." % (tid, vs.STYLES[st]["name"]), th)
        return self.make_video_async(tid, rec["topic"], th)

    def schedule_callback(self, cb, data):
        """vsc:<tid>:<ver>:<mode> -> 1-bosqich (kanal+vaqt ko'rsatiladi); vsy:... -> 2-bosqich: faqat shundan keyin Telegram rejalashtiradi."""
        import datetime
        from . import channel_schedule
        kind, tid, ver, mode = (data.split(":") + ["", "", ""])[:4]
        th = (cb.get("message") or {}).get("message_thread_id")
        try:
            self.tg.call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Qabul qilindi"})
        except TelegramError:
            pass
        self.reload_keys("videos")
        rec = self.state.get("videos", {}).get(tid)
        if not rec or str(rec["version"]) != ver or rec.get("status") != "approved_for_instagram":
            return self.send("Bu tugma eskirgan yoki video hali tasdiqlanmagan.", th)
        tz = datetime.timezone(datetime.timedelta(hours=5))                  # Toshkent
        now = datetime.datetime.now(tz)
        when = (now + datetime.timedelta(hours=1)) if mode == "1h" else (now + datetime.timedelta(days=1)).replace(hour=19, minute=0, second=0, microsecond=0)
        ch = self.tg.channel_id
        if not ch:
            return self.send("Kanal ulanmagan (TELEGRAM_CHANNEL_ID bo'sh).", th)
        if kind == "vsc":
            btn = [[{"text": "✅ Ha, rejalashtir", "callback_data": "vsy:%s:%s:%s" % (tid, ver, mode)}, {"text": "❌ Yo'q", "callback_data": "vsn:%s:%s:x" % (tid, ver)}]]
            return self.send("📅 Kanalga RO'YXATGA olinadi: %s v%s\nVaqt: %s (Toshkent)\nTelegram o'zi shu vaqtda chiqaradi (kompyuter o'chiq bo'lsa ham). Ommaga ko'rinadi." % (tid, ver, when.strftime("%Y-%m-%d %H:%M")), th, btn)
        if kind == "vsn":
            return self.send("Rejalashtirilmadi.", th)
        env = load_env()
        cap = ((rec["plan"].get("caption") or "") + "\n\n" + " ".join(rec["plan"].get("hashtags") or []))[:1000]
        sender = self.channel_sender or channel_schedule.telethon_sender(env)
        res = channel_schedule.schedule(ch, when, cap, sender, media=rec["path"], approved_by_owner=True, alert=lambda t: self.send(t, th))
        self.log("channel_schedule", id=tid, status=res["status"])
        if res["status"] == "scheduled":
            rec["scheduled_for"] = when.isoformat()
            self.save_keys("videos")
            return self.send("✅ %s v%s kanalga rejalashtirildi: %s (Toshkent)." % (tid, ver, when.strftime("%Y-%m-%d %H:%M")), th)
        if res["status"] == "duplicate":
            return self.send("Bu video shu vaqtga allaqachon rejalashtirilgan; takror qilinmadi.", th)
        if res["status"] == "refused":
            return self.send("Rejalashtirilmadi: %s." % res.get("why"), th)

    def analyze_sample_video(self, path, thread):
        from . import video_styles as vs
        an = vs.analyze_sample(path, describe=vs.claude_describe)
        st = vs.closest_style(an)
        look = an.get("look") or {}
        pal = vs.sanitize_palette(dict(zip(("bg1", "bg2", "accent", "ink"), (look.get("colors") or []) + [None] * 4)))
        prof = vs.load()
        prof["samples"] = (prof.get("samples", []) + [{"w": an.get("w"), "h": an.get("h"), "dur": an.get("dur"), "style": st, "mood": look.get("mood"), "colors": look.get("colors")}])[-10:]
        vs.save(prof)
        lines = ["🔍 Namunani tahlil qildim:", "• Format: %sx%s, %s s, ovoz: %s, kesishlar: %s" % (an.get("w"), an.get("h"), an.get("dur"), "bor" if an.get("audio") else "yo'q", an.get("cuts")),
                 "• Uslub: %s" % (look.get("style") or "aniqlanmadi"), "• Qahramon: %s" % (look.get("characters") or "-"), "• Kamera: %s" % (look.get("camera") or "-"),
                 "• Kayfiyat: %s" % (look.get("mood") or "-"), "• Ranglar: %s" % ", ".join((look.get("colors") or an.get("colors") or [])[:4])]
        self.send("\n".join(lines), thread)
        info = vs.STYLES[st]
        self.send("Menda eng yaqin uslub: %s (aniq nusxa emas, yaqinlashtirish). Shunda davom etamizmi?" % info["name"], thread)
        return self.propose_style(st, "namunaga o'xshash video", thread, {"palette": pal} if pal and st in ("cartoon", "3d") else None)

    def make_plan(self, text, days, thread, caller=None):
        from . import content_plan, ceo_chat
        try:
            plan = content_plan.generate(text, days, ceo_chat.facts(), caller or ceo_chat._call_claude)
        except Exception as e:
            plan = None
            self.log("error", err=self.tg._redact(e)[:150])
        if not plan:
            return self.send("⚠️ Rejani hozir tuza olmadim (Claude javob bermadi). Birozdan keyin qayta so'rang.", thread)
        self.send(content_plan.render(plan) + "\n\nTasdiqlasangiz ssenariy/video tayyorlashga o'tamiz. Tasdiqsiz hech narsa joylanmaydi.", thread,
                  [[{"text": "✅ Rejani tasdiqlayman", "callback_data": "pl_ok:" + plan["id"]},
                    {"text": "❌ Rad etaman", "callback_data": "pl_no:" + plan["id"]}]])
        return plan

    def delegate_to_agent(self, agent, task_text, thread, msg_id=None):
        path = os.path.join(STATE_DIR, "tasks.jsonl")
        n = sum(1 for _ in open(path, encoding="utf-8")) + 1 if os.path.exists(path) else 1
        task = {"id": "TG-%03d" % n, "ts": _now(), "text": task_text, "agent": agent, "from_topic": thread,
                "status": "routed", "approval_kind": None, "executed": False, "by": "ceo_chat"}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(task, ensure_ascii=False) + "\n")
        self.log("task", id=task["id"], agent=agent, approval=None)
        name = AGENTS.get(agent, (agent,))[0]
        dest = self.topic_of_agent(agent)
        if dest and dest != thread:
            self.send("🆕 %s: AI CEO topshirig'i\n«%s»" % (task["id"], task_text[:400]), dest)
        try:
            from . import office_notify
            office_notify.submit_to_panel(task_text, thread, ref="tg:%s" % msg_id)
            self.send("📥 %s → %s. Bajarilmoqda (panel), natija shu yerga keladi. Hech narsa joylanmaydi." % (task["id"], name), thread)
        except Exception as e:
            self.log("office_unreachable", err=self.tg._redact(e)[:120])
            self.send("📥 %s → %s qayd etildi. Panel javob bermadi, ish navbatda; panel yoqilganda bajariladi." % (task["id"], name), thread)
        return task

    # ---------------------------------------------------------------- AI Creator: видео қабул қилиш
    def download(self, file_id, name):
        """Сиз юборган файлни Telegram'дан иш папкасига олади (Bot API: 20 МБ гача)."""
        import urllib.request
        os.makedirs(INBOX, exist_ok=True)
        f = self.tg.call("getFile", {"file_id": file_id})
        dst = os.path.join(INBOX, "%s_%s" % (time.strftime("%H%M%S"), re.sub(r"[^\w.\-]", "_", name)))
        try:
            urllib.request.urlretrieve("%s/file/bot%s/%s" % (self.tg.base, self.tg._token, f["file_path"]), dst)
        except Exception as e:
            raise TelegramError("download: " + self.tg._redact(e))
        return dst

    def handle_video(self, m, thread):
        vid = m.get("video") or m.get("animation")
        doc = m.get("document") if (m.get("document") or {}).get("mime_type", "").startswith("video") else None
        v = vid or doc
        caption = (m.get("caption") or "").strip()
        t = self.state["topics"].get(str(thread or 0), {})
        if t.get("agent") != "ceo":
            return self.send("Видеони Direktor топигига юборинг: уни AI CEO қабул қилиб, AI Creator'га беради.", thread)
        size_mb = (v.get("file_size") or 0) / 1048576
        task = self._register(caption or "(видео, изоҳсиз)", "creator", thread, status="routed", extra={"attachment": v.get("file_name") or "video.mp4"})
        if size_mb > 20:
            return self.send("⚠️ %s: видео %.0f МБ, Telegram бот орқали 20 МБ гача олинади. Кичикроқ нусха юборинг." % (task["id"], size_mb), thread)
        self.send("📥 %s: видео қабул қилинди. AI CEO → AI Creator'га узатди, текширув бошланди…" % task["id"], thread)
        try:
            path = self.download(v["file_id"], v.get("file_name") or "video.mp4")
            pr = probe_video(path)
        except Exception as e:
            self.log("error", err=str(e)[:200])
            return self.send("❌ %s: видеони олишда хато: %s" % (task["id"], str(e)[:150]), thread)
        task["file"] = path
        self.state["last_video"] = {"path": path, "ts": time.time(), "probe": pr, "task": task["id"]}
        self.save()
        if not caption or any(w in norm(caption) for w in ("uslub", "namuna", "shunday", "shunga", "ohshat", "oxshat", "style")):
            try:
                return self.analyze_sample_video(path, thread)
            except Exception as e:
                self.log("error", err=self.tg._redact(e)[:150])
        self.report_creator(task, pr, caption, thread)

    def report_creator(self, task, pr, caption, thread):
        if not pr.get("ok"):
            return self.send("❌ AI Creator: %s: видео очилмади (%s)." % (task["id"], pr.get("error")), thread)
        warns = []
        if not pr["vertical_9x16"]:
            warns.append("9:16 эмас (%dx%d) — Reels/Stories учун мос эмас" % (pr["w"], pr["h"]))
        if not pr["audio"]:
            warns.append("овоз йўқ")
        if pr["dur"] > 90:
            warns.append("90 сониядан узун")
        body = "🎬 AI Creator ҳисоботи — %s\nФайл: %dx%d, %.1f с, %.1f МБ, %s, овоз: %s\nТекширув: %s" % (
            task["id"], pr["w"], pr["h"], pr["dur"], pr["mb"], pr["codec"], "бор" if pr["audio"] else "йўқ",
            "ҲАММАСИ ЯХШИ" if not warns else "; ".join(warns))
        copy = creator_copy(re.sub(r"(?i)instagram\w*|жойла\w*", "", caption).strip(" .,!"), pr)
        task["copy"] = copy
        if copy.get("ok"):
            body += "\n\n✍️ AI Creator тайёрлади:\nҲУК: %s\n\nИЗОҲ:\n%s\n\n%s" % (copy["hook"], copy["caption"], " ".join(copy["hashtags"]))
        else:
            body += "\n\n✍️ Матн ёзилмади: %s" % copy.get("error")
        ready = self.topic_of_agent("ready")
        want_post = needs_approval(caption) == "post" or "instagram" in norm(caption)
        if want_post:
            ok, st = instagram_ready()
            body += "\n\nСўров: Instagram'га жойлаш.\nInstagram'га жойлаш уланиши: %s." % ("ТАЙЁР" if ok else "УЛАНМАГАН (ҳозир жойлаб бўлмайди)")
            body += "\nТасдиқсиз ҳеч нарса жойланмайди."
            btn = [[{"text": "✅ Жойлашга тасдиқ", "callback_data": "ok:" + task["id"]}, {"text": "❌ Рад этаман", "callback_data": "no:" + task["id"]}]]
        else:
            btn = None
        if ready:
            self.send(body, ready, btn)
        self.send("✅ %s: AI Creator текширди. Ҳисобот «Tayyor ishlar» топигига юборилди." % task["id"], thread)
        task["status"] = "creator_checked"
        self.log("creator_report", id=task["id"], ok=not warns, want_post=want_post)

    def _register(self, text, agent, thread, status="routed", extra=None):
        path = os.path.join(STATE_DIR, "tasks.jsonl")
        n = sum(1 for _ in open(path, encoding="utf-8")) + 1 if os.path.exists(path) else 1
        task = {"id": "TG-%03d" % n, "ts": _now(), "text": text, "agent": agent, "from_topic": thread, "status": status, "executed": False}
        task.update(extra or {})
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(task, ensure_ascii=False) + "\n")
        self.log("task", id=task["id"], agent=agent)
        return task

    def list_library(self, thread):
        items = library()
        self.send("🎞 AI Creator кутубхонаси (real/content/out):\n" + ("\n".join("%d. %s" % (i + 1, x) for i, x in enumerate(items)) if items else "бўш")
                  + "\n\nКўрсатиш: /korsat <рақам> (Tayyor ishlar топигига фақат кўриш учун юборилади)", thread)

    def show_library_item(self, text, thread):
        parts = text.split()
        items = library()
        try:
            fn = items[int(parts[1]) - 1]
        except Exception:
            return self.send("Рақамни кўрсатинг: /korsat 1 (рўйхат: /videolar)", thread)
        path = os.path.join(OUT_DIR, fn)
        pr = probe_video(path)
        if pr.get("mb", 0) > 48:
            return self.send("%s: %.0f МБ — Telegram чегарасидан катта." % (fn, pr["mb"]), thread)
        task = self._register("Кутубхонадан кўрсатиш: " + fn, "creator", thread, status="shown")
        self.show_media("creator", path, "🎬 %s (%s)\nФақат кўриш учун. Тасдиқсиз ҳеч нарса жойланмайди." % (fn, task["id"]))
        self.send("%s: «%s» Tayyor ishlar топигига кўрсатиш учун юборилди." % (task["id"], fn), thread)


    # ---------------------------------------------------------------- AI Creator: видео яратиш иши
    WANT_VIDEO_VERBS = ["yarat", "tayyorla", "qil", "ishla", "tuz", "sdela", "sozda", "make", "create", "generate", "chiqar"]

    def wants_video(self, text):
        n = norm(text)
        return any(k in n for k in ("video", "reel", "ril")) and any(v in n for v in self.WANT_VIDEO_VERBS)

    def ops_async(self, kind, thread):
        """AI IT / AI QA: ҳақиқий диагностика ёки тезкор автотест (фонда), натижа шу топикка."""
        import threading
        from . import ops_agents
        self.send("🛠 AI IT диагностика бошлади…" if kind == "it" else "🧪 AI QA тезкор тестларни юритяпти (≈20–60 с)…", thread)

        def job():
            try:
                self.send(ops_agents.it_report() if kind == "it" else ops_agents.qa_report(), thread)
            except Exception as e:
                self.send("❌ %s хато: %s" % (kind.upper(), self.tg._redact(e)[:160]), thread)
        threading.Thread(target=job, daemon=True).start()

    def make_video_async(self, task_id, topic, thread, feedback=None):
        import threading
        threading.Thread(target=self._video_job, args=(task_id, topic, thread, feedback), daemon=True).start()

    def _video_job(self, task_id, topic, thread, feedback=None):
        import threading
        if not hasattr(self, "_vlock"):
            self._vlock = threading.Lock()
        if not self._vlock.acquire(blocking=False):
            return self.send("⏳ AI Creator ҳозир бошқа видео устида ишлаяпти. Тугагач, қайта ёзинг.", thread)
        try:
            self.reload_keys("videos")
            vids = self.state.setdefault("videos", {})
            rec = vids.get(task_id, {"topic": topic, "version": 0, "plan": None})
            prev = rec.get("plan") if feedback else None
            ver = rec["version"] + 1
            self.send("🎬 Video ustida ishlayapman, 2–4 daqiqa. Tayyor bo'lgach shu yerda ko'rasiz 🙂", thread)
            plan = plan_video(rec["topic"] if feedback else topic, feedback, prev)
            os.makedirs(OUT_DIR, exist_ok=True)
            out = os.path.join(OUT_DIR, "auto_%s_v%d.mp4" % (task_id, ver))
            style = rec.get("style") or "motion"
            if style in ("cartoon", "3d"):
                from . import video_styles
                video_styles.render_styled(plan, style, brand.COMPANY, out, AUTO_DIR)
            else:
                render_video(plan, out)
            rec["style"] = style
            pr = probe_video(out)
            rec.update(topic=rec["topic"] if feedback else topic, version=ver, plan=plan, path=out, probe=pr)
            vids[task_id] = rec
            self.save_keys('videos', 'pending_feedback')
            cap = "🎬 Video tayyor 😊\n«%s»\nUslub: %s · 9:16 · %.0f soniya\nMaqul bo'lsa tasdiqlang, bo'lmasa nimani o'zgartirishni ayting." % (plan["hook"], rec.get("style") or "motion", pr["dur"])
            btn = [[{"text": "✅ Маъқул", "callback_data": "vok:%s:%d" % (task_id, ver)}],
                   [{"text": "🔄 Қайта ишла", "callback_data": "vrw:%s:%d" % (task_id, ver)}],
                   [{"text": "❌ Рад этаман", "callback_data": "vno:%s:%d" % (task_id, ver)}]]
            rec["status"] = "ready"
            self.save_keys("videos", "pending_feedback")
            self.log("video_made", id=task_id, version=ver, style=style)
            if os.path.getsize(out) < 49 * 1048576:                  # Telegramga oldindan ko'rish uchun (joylash EMAS)
                try:
                    self.show_media("creator", out, cap, "video", btn, thread)
                except Exception as e:
                    self.log("error", err=self.tg._redact(e)[:150])
                    self.send("✅ Video tayyor, lekin Telegramga yuborib bo'lmadi (hajmi katta bo'lishi mumkin). Platformadagi «Tayyor ishlar» bo'limida ko'rasiz.", thread, btn)
            else:
                self.send("✅ Video tayyor (hajmi katta, platformada ko'rasiz). Tasdiqlaysizmi?", thread, btn)
        except Exception as e:
            self.log("error", err=self.tg._redact(e)[:200])
            self.send("😕 Video tayyorlashda muammo bo'ldi. Birozdan keyin qayta so'rang, men yana urinib ko'raman.", thread)
        finally:
            self._vlock.release()

    def video_callback(self, cb, data):
        kind, tid, ver, extra = (data.split(":") + ["", "", ""])[:4]
        thread = (cb.get("message") or {}).get("message_thread_id")
        self.reload_keys("videos", "pending_feedback")
        vids = self.state.get("videos", {})
        rec = vids.get(tid)
        if not rec or str(rec["version"]) != ver:
            return self.send("Бу тугма эски версияга тегишли (v%s). Янги видеодаги тугмани ишлатинг." % ver, thread)
        with open(os.path.join(STATE_DIR, "decisions.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": _now(), "decision": data}, ensure_ascii=False) + "\n")
        if kind == "vch":                       # 1-босқич: канал номи ва изоҳни кўрсатиб, ИККИНЧИ марта тасдиқ сўраш
            ch = self.tg.channel_id
            if not ch:
                return self.send("Канал уланмаган (TELEGRAM_CHANNEL_ID бўш).", thread)
            try:
                title = self.tg.call("getChat", {"chat_id": int(ch)}).get("title", "?")
            except TelegramError as e:
                return self.send("Каналга киролмадим: %s. Бот каналда администратор (пост ҳуқуқи билан) бўлиши керак." % str(e)[:120], thread)
            mid = (cb.get("message") or {}).get("message_id")
            btn = [[{"text": "✅ Ҳа, каналга жойла", "callback_data": "vcy:%s:%s:%s" % (tid, ver, mid)}],
                   [{"text": "❌ Йўқ", "callback_data": "vcn:%s:%s" % (tid, ver)}]]
            return self.send("📣 «%s» каналига АЙНАН шу видео жойлансинми?\nВидео: %s v%s\nИзоҳ: %s\nЖойлангач қайтариб бўлмайди (каналдаги обуначилар кўради)." % (
                title, tid, ver, (rec["plan"].get("caption") or "")[:200]), thread, btn)
        if kind == "vcn":
            return self.send("Каналга жойланмади.", thread)
        if kind == "vcy":                       # 2-босқич: фақат шундан кейин жойланади; эга ва тугма версияси текширилган
            ch, mid = self.tg.channel_id, extra
            if not ch or not mid:
                return self.send("Канал ёки хабар аниқланмади — жойланмади.", thread)
            cap = ((rec["plan"].get("caption") or "") + "\n\n" + " ".join(rec["plan"].get("hashtags") or []))[:1000]
            try:
                self.tg.call("copyMessage", {"chat_id": int(ch), "from_chat_id": self.group, "message_id": int(mid), "caption": cap})
            except TelegramError as e:
                return self.send("❌ Каналга жойлаб бўлмади: %s" % str(e)[:160], thread)
            rec["channel_posted"] = _now()
            self.save_keys('videos', 'pending_feedback')
            self.log("channel_post", id=tid, version=ver)
            return self.send("✅ %s v%s каналга жойланди." % (tid, ver), thread)
        if kind == "vok":
            rec["status"] = "approved_for_instagram"
            self.save_keys('videos', 'pending_feedback')
            with open(os.path.join(STATE_DIR, "approved_queue.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": _now(), "task": tid, "version": rec["version"], "path": rec["path"], "caption": rec["plan"]["caption"],
                                    "hashtags": rec["plan"]["hashtags"], "posted": False}, ensure_ascii=False) + "\n")
            self.send("✅ %s v%s маъқул деб қайд этилди (Instagram'га жойлаш тасдиғи). Жойлаш навбатга қўйилди; Instagram уланиши ҳозир ботда йўқ, шунинг учун ҲАЛИ ЖОЙЛАНМАДИ." % (tid, ver), thread)
            self.send("📅 Telegram kanalga rejalashtiraymi? (keyingi bosqichda yana bir marta tasdiq so'rayman)", thread,
                      [[{"text": "🕐 1 soatdan keyin", "callback_data": "vsc:%s:%s:1h" % (tid, ver)}, {"text": "🌙 Ertaga 19:00", "callback_data": "vsc:%s:%s:19" % (tid, ver)}]])
        elif kind == "vrw":
            self.state["pending_feedback"] = {"task": tid, "version": rec["version"], "thread": thread}
            self.save_keys('videos', 'pending_feedback')
            self.send("🔄 Нимани ўзгартирай? Оддий тилда ёзинг (масалан: «ҳукни қисқароқ қил», «иккинчи фикрни бизнесга боғла»). Шу хабарингиз бўйича янги версия тайёрлайман.", thread)
        elif kind == "vno":
            rec["status"] = "rejected"
            self.save_keys('videos', 'pending_feedback')
            self.send("❌ %s v%s рад этилди. Жойланмайди." % (tid, ver), thread)

    def status(self, thread):
        path = os.path.join(STATE_DIR, "tasks.jsonl")
        n = sum(1 for _ in open(path, encoding="utf-8")) if os.path.exists(path) else 0
        bound = sum(1 for t in self.state["topics"].values() if t.get("agent"))
        self.send("✅ AI Office бот ишлаяпти.\nВазифалар: %d | Топиклар: %d (боғланган: %d)\nЖойлаш: ЎЧИРИЛГАН (тасдиқсиз ҳеч нарса чиқмайди)" % (n, len(self.state["topics"]), bound), thread)

    def list_topics(self, thread):
        rows = ["#%s — %s → %s" % (tid, t.get("name") or "номи номаълум", AGENTS[t["agent"]][0] if t.get("agent") else "боғланмаган")
                for tid, t in self.state["topics"].items()]
        self.send("Топиклар:\n" + ("\n".join(rows) if rows else "ҳали аниқланмаган: ҳар топикка бирор хабар ёзинг."), thread)

    def bind(self, text, thread):
        parts = text.split()
        if not thread or len(parts) < 2 or parts[1].lower() not in AGENTS:
            return self.send("Топик ичида ёзинг: /bog ceo|creator|marketing|sales|curator|finance|learning", thread)
        t = self.state["topics"].setdefault(str(thread), {"name": None, "agent": None})
        t["agent"] = parts[1].lower()
        self.save()
        self.send("Топик #%s → %s боғланди." % (thread, AGENTS[t["agent"]][0]), thread)

    def handle_callback(self, cb):
        if cb.get("from", {}).get("id") != self.owner:
            return
        data = cb.get("data", "")
        if data[:4] in ("vok:", "vrw:", "vno:", "vch:", "vcy:", "vcn:"):
            self.tg.call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Қабул қилинди"})
            return self.video_callback(cb, data)
        if data[:6] in ("st_ok:", "st_no:"):
            return self.style_callback(cb, data)
        if data[:4] in ("vsc:", "vsy:", "vsn:"):
            return self.schedule_callback(cb, data)
        if data[:6] in ("pl_ok:", "pl_no:"):
            from . import content_plan
            try:
                self.tg.call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Qabul qilindi"})
            except TelegramError:
                pass                     # eskirgan tugma ID'si qarorni to'xtatmasin
            p = content_plan.decide(data[6:], data.startswith("pl_ok:"))
            th = (cb.get("message") or {}).get("message_thread_id")
            if not p:
                return self.send("Bu reja allaqachon hal qilingan yoki topilmadi.", th)
            self.log("plan_decision", id=p["id"], status=p["status"])
            return self.send(("✅ %s tasdiqlandi. Birinchi videoni tayyorlash uchun «1-kun videosini tayyorla» deb yozing; joylash alohida tasdiq bilan." if p["status"] == "approved"
                              else "❌ %s rad etildi.") % p["id"], th)
        self.tg.call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Қарор ёзилди"})
        self.log("decision", data=data)
        msg = cb.get("message") or {}
        with open(os.path.join(STATE_DIR, "decisions.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": _now(), "decision": data}, ensure_ascii=False) + "\n")
        if data.startswith("ok:"):
            ok, st = instagram_ready()
            if not ok:
                return self.send("Қарор қайд этилди: тасдиқландингиз. Лекин Instagram'га жойлаш уланиши ҳали йўқ, шунинг учун ҲЕЧ НАРСА ЖОЙЛАНМАДИ. Уланиш алоҳида текширилиб, сиздан рухсат сўралади.", msg.get("message_thread_id"))
        self.send("Қарор қайд этилди: %s. Бу босқичда ҳеч нарса жойланмайди ва юборилмайди: бажариш агентлар уланганда ва яна сизнинг тасдиғингиз билан бўлади." % ("тасдиқланди" if data.startswith("ok:") else "рад этилди"), msg.get("message_thread_id"))

    # ---------------------------------------------------------------- видео/карусель кўрсатиш
    def show_media(self, agent, path, caption, kind="video", buttons=None, thread_id=None):
        """Тайёр файлни фақат гуруҳдаги Creator топигига КЎРСАТИШ учун юборади. Жойламайди."""
        tid = thread_id or self.topic_of_agent("ready") or self.topic_of_agent(agent)
        import mimetypes, uuid, urllib.request
        boundary = uuid.uuid4().hex
        field = {"video": "video", "photo": "photo", "document": "document"}[kind]
        parts = []
        def add(n, v):
            parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, n, v)).encode("utf-8"))
        add("chat_id", self.group)
        if tid:
            add("message_thread_id", tid)
        add("caption", caption[:1000])
        if buttons:
            add("reply_markup", json.dumps({"inline_keyboard": buttons}))
        fn = os.path.basename(path)
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n" % (boundary, field, fn, mimetypes.guess_type(fn)[0] or "application/octet-stream")).encode("utf-8"))
        parts.append(open(path, "rb").read())
        parts.append(("\r\n--%s--\r\n" % boundary).encode())
        req = urllib.request.Request("https://api.telegram.org/bot%s/send%s" % (self.tg._token, field.capitalize()),
                                     data=b"".join(parts), headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
        try:
            return json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8"))
        except Exception as e:
            raise TelegramError("send%s: %s" % (field, self.tg._redact(e)))

    # ---------------------------------------------------------------- ишга тушириш
    def acquire_lock(self):
        if os.path.exists(LOCK):
            try:
                pid = int(open(LOCK).read().strip())
                os.kill(pid, 0)
                raise TelegramError("Бот аллақачон ишлаяпти (жараён %d)" % pid)
            except (ValueError, OSError):
                pass
        open(LOCK, "w").write(str(os.getpid()))

    def run(self):
        self.acquire_lock()
        try:
            self.log("start")
            while True:
                try:
                    ups = self.tg.call("getUpdates", {"offset": self.state["offset"], "timeout": 25,
                                                      "allowed_updates": ["message", "edited_message", "callback_query"]}, timeout=40)
                except TelegramError as e:
                    self.log("error", err=str(e)[:200])
                    time.sleep(5)
                    continue
                for u in ups:
                    try:
                        self.handle(u)
                    except Exception as e:  # битта хато ботни тўхтатмасин
                        self.log("error", err=self.tg._redact(e)[:200])
                    self.state["offset"] = u["update_id"] + 1
                    self.save()
        finally:
            if os.path.exists(LOCK):
                os.remove(LOCK)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = argv[1] if len(argv) > 1 else "selftest"
    bot = MoonBot()
    if cmd == "selftest":
        ch = bot.tg.call("getChat", {"chat_id": bot.group})
        me = bot.tg.call("getMe")
        mem = bot.tg.call("getChatMember", {"chat_id": bot.group, "user_id": me["id"]})
        print("Гуруҳ:", ch.get("title"), "| форум:", ch.get("is_forum"))
        print("Бот гуруҳда:", mem.get("status"), "| топикларни бошқара олади:", mem.get("can_manage_topics"), "| хабар ёза олади:", mem.get("can_send_messages", True))
    elif cmd == "report-test":
        r = bot.send("🧪 ТЕСТ ҳисобот: AI Office бот гуруҳга уланди. Бу синов хабари, ҳеч нарса жойланмаган.")
        print("юборилди, message_id:", r.get("message_id"))
    elif cmd == "make-video":
        topic = argv[2]
        task = bot._register(topic, "creator", None)
        bot._video_job(task["id"], topic, bot.topic_of_agent("ceo"))
    elif cmd == "run":
        bot.run()


if __name__ == "__main__":
    main(sys.argv)
