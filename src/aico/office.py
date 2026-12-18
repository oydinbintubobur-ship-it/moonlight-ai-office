# -*- coding: utf-8 -*-
"""Moonlight AI Office: агентлар занжири (AI CEO → AI Marketing → AI Creator) ҲАҚИҚАТАН бажарилади.

Нима қилади (Claude Code обунаси орқали, пуллик API йўқ; Remotion/FFmpeg локал):
  1) AI CEO   — топшириқни тушунади, тури ва мавзусини аниқлайди, ишни тақсимлайди (ёки ўзи жавоб беради).
  2) AI Marketing — тасдиқланган билим базаси (KB) асосида қисқа маркетинг брифи (бурчак, асосий хабар, нималардан қочиш).
  3) AI Creator — бриф асосида сценарий ёзади ва видео яратади (Remotion), «Тайёр ишлар»га қўяди.
ХАВФСИЗЛИК: ҳеч нарса ижтимоий тармоққа жойланмайди, ҳеч кимга хабар юборилмайди. Видео фақат «тайёр» ҳолатида тасдиқни кутади.
Ҳар агентнинг ҳолати: ишлаяпти / кутаяпти / хатолик. Ҳолат файлда сақланади: компьютер қайта ёқилса, тугалланмаган иш давом этади.
"""
import json
import os
import re
import threading
import time
import traceback

from . import brand
from .telegram_api import ROOT

DIR = os.path.join(ROOT, "real", "workspace", "office")
TASKS = os.path.join(DIR, "tasks.json")
KB = os.path.join(ROOT, "real", "data", "kb.json")
AGENTS = [("ceo", "AI CEO", "Топшириқни тушунади, ишни тақсимлайди"),
          ("marketing", "AI Marketing", "KB асосида маркетинг брифи тузади"),
          ("creator", "AI Creator", "Сценарий ва видео (Remotion) яратади")]
MAX_PER_HOUR = 8            # обунани асраш: соатига максимал топшириқ


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z"


_MIX = re.compile(r"\b(?=\w*[а-яёқғҳўА-ЯЁҚҒҲЎ])(?=\w*[A-Za-z])\w+\b")


def mixed_script(plan):
    """Кирилл сўз ичида лотин ҳарф (масалан «қoralamasini») — сифат хатоси. Топилган сўзларни қайтаради."""
    txt = " ".join([plan.get("hook", ""), plan.get("cta", ""), plan.get("caption", "")] + [p["title"] + " " + p["text"] for p in plan.get("points", [])])
    return _MIX.findall(txt)


def _norm(t):
    return re.sub(r"\s+", " ", (t or "").lower())


class Office:
    def __init__(self, legacy_submit=None, notify=None):
        self.path = TASKS                           # ҳар Office ўз файлини эслаб қолади (синовда ўзаро аралашмайди)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.lock = threading.RLock()
        self.legacy = legacy_submit
        self.notify = notify                         # натижани Telegram'га юбориш (ихтиёрий)
        self.tasks = self._load()
        self.state = {a[0]: {"state": "waiting", "task": None, "since": _now(), "error": None, "last_ok": None} for a in AGENTS}
        for t in self.tasks:                     # қайта ёқилганда тугалланмаган ишлар навбатга қайтади
            if t["status"] in ("running", "queued"):
                t["status"] = "queued"
        self._save()
        self.wake = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()
        self.wake.set()

    # ------------------------------------------------------------ сақлаш
    def _load(self):
        try:
            return json.load(open(self.path, encoding="utf-8"))
        except Exception:
            return []

    def _save(self):
        tmp = self.path + ".tmp"
        json.dump(self.tasks, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ ташқи интерфейс
    def submit(self, text, source="platform", ref=None, meta=None):
        text = (text or "").strip()
        if not (5 <= len(text) <= 1500):
            raise ValueError("топшириқ 5 дан 1500 белгигача бўлиши керак")
        with self.lock:
            if ref and any(t.get("ref") == ref for t in self.tasks):
                return next(t for t in self.tasks if t.get("ref") == ref)          # такрор юборилса, дубль яратилмайди
            hour_ago = time.time() - 3600
            recent = sum(1 for t in self.tasks if t.get("t", 0) > hour_ago)
            if recent >= MAX_PER_HOUR:
                raise ValueError("соатлик лимит (%d топшириқ): Claude обунасини асраш учун" % MAX_PER_HOUR)
            t = {"id": "OF-%03d" % (len(self.tasks) + 1), "text": text, "source": source, "ref": ref, "created": _now(), "t": time.time(),
                 "status": "queued", "meta": meta or {}, "intent": None, "topic": None, "stages": {}, "result": None, "error": None}
            self.tasks.append(t)
            self._save()
        self.wake.set()
        return t

    def retry(self, tid):
        with self.lock:
            t = next((x for x in self.tasks if x["id"] == tid), None)
            if not t or t["status"] != "error":
                raise ValueError("қайта уриниш мумкин эмас")
            for k, s in list(t["stages"].items()):
                if s.get("status") == "error":
                    del t["stages"][k]
            t["status"], t["error"], t["notified"] = "queued", None, False
            self._save()
        self.wake.set()
        return t

    def snapshot(self):
        with self.lock:
            ag = []
            for aid, name, role in AGENTS:
                s = self.state[aid]
                ag.append({"id": aid, "name": name, "role": role, "state": s["state"], "task": s["task"], "since": s["since"],
                           "error": s["error"], "last_ok": s["last_ok"]})
            tasks = [{k: t.get(k) for k in ("id", "text", "status", "intent", "topic", "created", "result", "error")} |
                     {"stages": {k: {"status": v.get("status"), "summary": v.get("summary"), "detail": self._detail(k, v)} for k, v in t["stages"].items()}}
                     for t in self.tasks[-12:][::-1]]
            return {"agents": ag, "tasks": tasks, "queued": sum(1 for t in self.tasks if t["status"] == "queued")}

    @staticmethod
    def _detail(aid, v):
        o = v.get("output") or {}
        if aid == "ceo":
            return {"йўриқнома": o.get("plan"), "тури": o.get("intent")}
        if aid == "marketing":
            return {"бурчак": o.get("angle"), "асосий хабар": o.get("key_message"), "ҳук ғоялари": o.get("hook_ideas"), "қочиш": o.get("avoid")} if "angle" in o else {"контент": str(o.get("deliverable", ""))[:600]}
        if aid == "creator":
            return {"ҳук": o.get("hook"), "файл": o.get("file"), "ўлчам": "%sx%s, %.0f с" % (o.get("w"), o.get("h"), o.get("dur") or 0)}
        return None

    # ------------------------------------------------------------ ишчи ип
    def _set(self, aid, st, task=None, error=None):
        with self.lock:
            s = self.state[aid]
            if s["state"] != st:
                s["since"] = _now()
            s["state"], s["task"], s["error"] = st, task, error
            if st == "waiting" and error is None:
                pass

    def _loop(self):
        while True:
            self.wake.wait(30)
            self.wake.clear()
            while True:
                with self.lock:
                    t = next((x for x in self.tasks if x["status"] == "queued"), None)
                    if t:
                        t["status"] = "running"
                        self._save()
                if not t:
                    break
                try:
                    self._run(t)
                except Exception as e:
                    traceback.print_exc()
                    with self.lock:
                        t["status"], t["error"] = "error", "%s: %s" % (type(e).__name__, str(e)[:200])
                        self._save()
                self._notify(t)

    def _notify(self, t):
        if not self.notify or t.get("notified"):
            return
        for attempt in range(3):                      # тармоқ вақтинча узилса, қайта уриниш
            try:
                self.notify(t)
                t["notified"] = True
                t.pop("notify_error", None)
                break
            except Exception as e:
                t["notify_error"] = "%s: %s" % (type(e).__name__, str(e)[:160])
                time.sleep(2 if attempt < 2 and not os.environ.get("AICO_TEST_FAST") else 0)
        with self.lock:
            self._save()

    def _stage(self, t, aid, fn):
        """Битта агент босқичи: ҳолат ёзилади, натижа сақланади (қайта ёқилганда ўтказиб юборилади)."""
        st = t["stages"].get(aid)
        if st and st.get("status") == "done":
            return st["output"]
        self._set(aid, "running", t["id"])
        t["stages"][aid] = {"status": "running", "started": _now()}
        with self.lock:
            self._save()
        try:
            out, summary = fn()
        except Exception as e:
            msg = "%s: %s" % (type(e).__name__, str(e)[:200])
            t["stages"][aid] = {"status": "error", "error": msg, "summary": msg}
            self._set(aid, "error", t["id"], msg)
            with self.lock:
                self._save()
            raise
        t["stages"][aid] = {"status": "done", "output": out, "summary": summary, "started": t["stages"][aid].get("started"), "finished": _now()}
        with self.lock:
            self.state[aid]["last_ok"] = _now()
            self._save()
        self._set(aid, "waiting", None, None)
        return out

    def _run(self, t):
        ceo = self._stage(t, "ceo", lambda: self._ceo(t))
        t["intent"], t["topic"] = ceo.get("intent"), ceo.get("topic")
        if ceo["intent"] == "campaign" and self.legacy:
            job = self.legacy(t["text"])
            t["result"] = "Кампания жараёни ишга тушди: " + str((job or {}).get("id", ""))
            t["status"] = "done"
        elif ceo["intent"] == "content":
            doc = self._stage(t, "marketing", lambda: self._marketing_content(t, ceo))
            t["result"] = doc["deliverable"]
            t["status"] = "done"
        elif ceo["intent"] != "video":
            t["result"] = ceo.get("reply") or "Жавоб тайёр эмас"
            t["status"] = "done"
        else:
            brief = self._stage(t, "marketing", lambda: self._marketing(t, ceo))
            vid = self._stage(t, "creator", lambda: self._creator(t, ceo, brief))
            t["result"] = "Видео тайёр: «%s». «Тайёр ишлар» бўлимида кўриб чиқишни кутяпти (жойланмайди)." % vid["hook"]
            t["status"] = "done"
        with self.lock:
            self._save()

    # ------------------------------------------------------------ агентлар
    def _claude(self, system, user, timeout=240):
        from .telegram_bot import _claude_json
        return _claude_json(system, user, timeout)

    def _ceo(self, t):
        system = ("Сен " + brand.COMPANY + " (" + brand.DESCRIPTION + ")" " компаниясининг AI CEO'исан. "
                  "Эгасининг топшириғини тушун ва ишни тақсимла. Фақат ўзбек тили (кирилл). Ҳеч нарса жойланмайди ва ҳеч кимга юборилмайди. "
                  "Жавобни ФАҚАТ JSON қилиб бер: {\"intent\": \"video\" (Reels/видео яратиш керак) | \"content\" (пост, карусель, изоҳ, ҳештег, контент режаси матни керак) | \"campaign\" (ФАҚАТ матнда аниқ курс номи ВА ариза сони/мақсад рақами бўлса) | \"answer\" (савол, маслаҳат, ҳисобот — ўзинг жавоб бер). Шубҳа бўлса campaign ТАНЛАМА. "
                  "\"topic\": \"видео учун аниқ мавзу (бўлмаса бўш)\", \"plan\": [\"агентларга қисқа йўриқнома, 2-4 банд\"], "
                  "\"reply\": \"intent=answer бўлса, 3-8 қатор тайёр жавоб; бошқача бўлса бўш\"}. "
                  "Қоида: даромад ваъда қилма; ёлғон даъво йўқ.")
        j = self._claude(system, "Топшириқ: " + t["text"])
        intent = j.get("intent") if j.get("intent") in ("video", "content", "campaign", "answer") else "answer"
        out = {"intent": intent, "topic": str(j.get("topic") or t["text"])[:200], "plan": [str(x)[:140] for x in (j.get("plan") or [])][:4],
               "reply": str(j.get("reply") or "")[:1500]}
        return out, "%s · мавзу: %s" % (intent, out["topic"][:80])

    def _kb_facts(self):
        try:
            ent = json.load(open(KB, encoding="utf-8"))["entries"]
        except Exception:
            return ""
        ok = [e for e in ent if e.get("status") == "approved" and e.get("kb_id") in
              ("KB-OWNER-PROFILE", "KB-COURSES-OVERVIEW", "KB-BRAND-VOICE", "KB-FORBIDDEN-PROMISES", "KB-APPROVAL-RULES")]
        return "\n".join("- %s: %s" % (e["title"], str(e["content"])[:300]) for e in ok)

    def _marketing(self, t, ceo):
        system = ("Сен Moonlight AI'нинг AI Marketing агентисан. Фақат берилган ТАСДИҚЛАНГАН фактлардан фойдалан, янги факт ёки нарх тўқима. "
                  "Фақат ўзбек тили (кирилл). Жавобни ФАҚАТ JSON қилиб бер: {\"angle\": \"видеонинг бурчаги (1 жумла)\", \"audience\": \"кимга\", "
                  "\"key_message\": \"битта асосий хабар\", \"avoid\": [\"нималардан қочиш, 2-4 банд\"], \"hook_ideas\": [\"3 та ҳук ғояси\"]}")
        user = "CEO топшириғи: %s\nМавзу: %s\nCEO йўриқномаси: %s\nТасдиқланган фактлар:\n%s" % (t["text"], ceo["topic"], "; ".join(ceo["plan"]), self._kb_facts())
        j = self._claude(system, user)
        out = {"angle": str(j.get("angle", ""))[:200], "audience": str(j.get("audience", ""))[:120], "key_message": str(j.get("key_message", ""))[:200],
               "avoid": [str(x)[:100] for x in (j.get("avoid") or [])][:4], "hook_ideas": [str(x)[:100] for x in (j.get("hook_ideas") or [])][:3]}
        if not out["angle"] or not out["key_message"]:
            raise ValueError("маркетинг брифи тўлиқ эмас")
        return out, "бурчак: %s" % out["angle"][:90]

    def _marketing_content(self, t, ceo):
        system = ("Сен Moonlight AI'нинг AI Marketing агентисан. Фақат тасдиқланган фактлардан фойдалан, нарх ва даромад ВАЪДА ҚИЛМА, янги факт тўқима. "
                  "Фақат ўзбек тили (кирилл), 'сиз', дўстона ва содда. Сўралган контентни (пост, карусель, изоҳ, ҳештег, режа) тайёр матн қилиб бер. "
                  "Жавобни ФАҚАТ JSON қилиб бер: {\"deliverable\": \"тайёр контент матни (макс 1500 белги)\"}. Ҳеч нарса жойланмайди: бу қоралама.")
        j = self._claude(system, "Топшириқ: %s\nМавзу: %s\nТасдиқланган фактлар:\n%s" % (t["text"], ceo["topic"], self._kb_facts()))
        d = str(j.get("deliverable", "")).strip()[:1500]
        if len(d) < 30:
            raise ValueError("контент матни тўлиқ эмас")
        return {"deliverable": d}, "контент қоралама: %d белги" % len(d)

    def _creator(self, t, ceo, brief):
        from . import ready_works
        from .telegram_bot import plan_video, render_video, probe_video, OUT_DIR
        topic = "%s. Маркетинг брифи: бурчак — %s; асосий хабар — %s; аудитория — %s; ҳук ғоялари: %s; қочиш: %s." % (
            ceo["topic"], brief["angle"], brief["key_message"], brief["audience"], " | ".join(brief["hook_ideas"]), "; ".join(brief["avoid"]))
        plan, bad = None, []
        for _ in range(3):                                   # сифат назорати: аралаш алифбо чиқса, қайта ёздиради
            plan = plan_video(topic[:900] + (" ДИҚҚАТ: фақат кирилл ҳарфлар билан ёз, сўз ичида лотин ҳарф бўлмасин." if bad else ""))
            bad = mixed_script(plan)
            if not bad:
                break
        if bad:
            raise ValueError("сценарийда аралаш алифбо: %s" % ", ".join(bad[:3]))
        os.makedirs(OUT_DIR, exist_ok=True)
        out = os.path.join(OUT_DIR, "auto_%s_v1.mp4" % t["id"])
        render_video(plan, out)
        pr = probe_video(out)
        if not pr.get("ok") or not os.path.exists(out) or os.path.getsize(out) < 100000:
            raise ValueError("видео файли яратилмади ёки бузуқ")
        ready_works._save_video(t["id"], {"topic": ceo["topic"], "version": 1, "plan": plan, "path": out, "probe": pr, "status": "ready", "office": True})
        return {"hook": plan["hook"], "file": os.path.basename(out), "w": pr.get("w"), "h": pr.get("h"), "dur": pr.get("dur")}, \
            "видео: «%s» %sx%s, %.0f с" % (plan["hook"], pr.get("w"), pr.get("h"), pr.get("dur") or 0)
