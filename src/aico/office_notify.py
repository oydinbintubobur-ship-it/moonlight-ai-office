# -*- coding: utf-8 -*-
"""Office натижасини Telegram'га юборади (фақат эганинг битта гуруҳига) ва бот → панел кўприги.

• Notifier.on_done(task): CEO жавоби — Direktor топигига; тайёр MP4 — «Tayyor ishlar» топигига (3 тугма: Маъқул/Қайта/Рад).
  ҲЕЧ НАРСА ижтимоий тармоққа жойланмайди; тугмалар фақат қарор қайд этади.
• submit_to_panel(text, thread, ref): Telegram ботдан панелдаги Office'га вазифа беради (локал, 127.0.0.1)."""
import json
import mimetypes
import os
import re
import urllib.request
import uuid

from .telegram_api import ROOT, Telegram, TelegramError

STATE = os.path.join(ROOT, "real", "workspace", "telegram", "state.json")
PANEL = os.environ.get("MOONLIGHT_PANEL", "http://127.0.0.1:8778")


def _topics():
    try:
        return json.load(open(STATE, encoding="utf-8")).get("topics", {})
    except Exception:
        return {}


def topic_of(agent):
    for k, t in _topics().items():
        if t.get("agent") == agent:
            return int(k)
    return None


class Notifier:
    def __init__(self, tg=None):
        self.tg = tg or Telegram()
        self.group = int(self.tg.group_id)

    def text(self, text, thread=None, buttons=None):
        p = {"chat_id": self.group, "text": text[:3900]}
        if thread:
            p["message_thread_id"] = thread
        if buttons:
            p["reply_markup"] = {"inline_keyboard": buttons}
        return self.tg.call("sendMessage", p)

    def video(self, path, caption, thread=None, buttons=None):
        b = uuid.uuid4().hex
        parts = []

        def add(n, v):
            parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, n, v)).encode("utf-8"))
        add("chat_id", self.group)
        if thread:
            add("message_thread_id", thread)
        add("caption", caption[:1000])
        add("supports_streaming", "true")
        if buttons:
            add("reply_markup", json.dumps({"inline_keyboard": buttons}))
        fn = os.path.basename(path)
        parts.append(('--%s\r\nContent-Disposition: form-data; name="video"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (b, fn, mimetypes.guess_type(fn)[0] or "video/mp4")).encode("utf-8"))
        parts.append(open(path, "rb").read())
        parts.append(("\r\n--%s--\r\n" % b).encode())
        req = urllib.request.Request("%s/bot%s/sendVideo" % (os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org"), self.tg._token), data=b"".join(parts),
                                     headers={"Content-Type": "multipart/form-data; boundary=" + b})
        try:
            res = json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8"))
        except Exception as e:
            raise TelegramError("sendVideo: " + self.tg._redact(e))
        if not res.get("ok"):
            raise TelegramError("sendVideo: %s" % res.get("description"))
        return res["result"]

    def on_done(self, task):
        """Натижани юборади, кейин «Hisobotlar» топигига бир қатор ҳисобот қўшади (топик йўқ бўлса — ўтказиб юборади)."""
        try:
            return self._deliver(task)
        finally:
            rep = topic_of("reports")
            if rep:
                try:
                    self.text("%s %s · %s · %s" % ("✅" if task["status"] == "done" else "❌", task["id"], task.get("intent") or "?",
                                                  (task.get("topic") or task.get("text") or "")[:90]), rep)
                except Exception:
                    pass

    def _deliver(self, task):
        """Office вазифаси тугагач чақирилади. Хато бўлса вазифа ҳолатига тегмайди (чақирувчи ушлайди)."""
        thread = (task.get("meta") or {}).get("thread") or topic_of("ceo")
        tid = task["id"]
        if task["status"] == "error":
            return self.text("❌ %s: бажариб бўлмади: %s\nПлатформада «қайта уриниш» мумкин." % (tid, str(task.get("error"))[:300]), thread)
        if task.get("intent") == "video":
            from . import ready_works
            ready = topic_of("ready") or thread
            v = (ready_works._read().get("videos") or {}).get(tid)
            if v and os.path.exists(v["path"]):
                cap = "🎬 %s · v%s\nҲУК: %s\n%dx%d, %.0f с, овоз бор\n\nИЗОҲ: %s\n%s\nТасдиқсиз жойланмайди." % (
                    tid, v["version"], v["plan"]["hook"], v["probe"]["w"], v["probe"]["h"], v["probe"]["dur"], v["plan"]["caption"][:300], " ".join(v["plan"]["hashtags"][:7]))
                btn = [[{"text": "✅ Маъқул", "callback_data": "vok:%s:%s" % (tid, v["version"])}],
                       [{"text": "🔄 Қайта ишла", "callback_data": "vrw:%s:%s" % (tid, v["version"])}],
                       [{"text": "❌ Рад этаман", "callback_data": "vno:%s:%s" % (tid, v["version"])}]]
                if self.tg.channel_id:
                    btn.insert(1, [{"text": "📣 Каналга жойлаш (тасдиқ сўралади)", "callback_data": "vch:%s:%s" % (tid, v["version"])}])
                self.video(v["path"], cap, ready, btn)
                if thread and thread != ready:
                    self.text("✅ %s: CEO → Marketing → Creator тугади. Видео «Tayyor ishlar» топигида (тасдиқ кутяпти)." % tid, thread)
                return
        return self.text("✅ %s тайёр (CEO%s):\n%s" % (tid, " → Marketing" if "marketing" in task.get("stages", {}) else "", str(task.get("result") or "")[:3000]), thread)


def submit_to_panel(text, thread=None, ref=None, timeout=10):
    """Бот → панел: вазифани Office'га беради. Панел ўчиқ бўлса, URLError кўтарилади (чақирувчи эгага айтади)."""
    html = urllib.request.urlopen(PANEL + "/", timeout=timeout).read().decode("utf-8")
    m = re.search(r'const CSRF = "([^"]+)"', html)
    if not m:
        raise RuntimeError("панел CSRF топилмади")
    body = json.dumps({"text": text, "meta": {"thread": thread}, "ref": ref}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(PANEL + "/api/office/tasks", data=body, headers={"Content-Type": "application/json", "X-CSRF-Token": m.group(1), "Origin": PANEL})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8"))["task"]
