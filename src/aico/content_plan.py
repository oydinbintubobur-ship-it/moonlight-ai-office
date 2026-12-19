# -*- coding: utf-8 -*-
"""1 kunlik / 7 kunlik kontent rejasi: Claude tuzadi, egasi Telegramda tasdiqlaydi. Hech narsa joylanmaydi.
Reja holati: draft -> approved (egasi tugma bosdi) | rejected. Joylash alohida, ikkinchi tasdiq bilan (channel_schedule)."""
import json
import os
import re
import time

from .telegram_api import ROOT

STATE_DIR = os.path.join(ROOT, "real", "workspace", "telegram")
PATH = os.path.join(STATE_DIR, "plans.json")
SYSTEM = """Sen AI marketing mutaxassisisan. Egasining kompaniyasi va auditoriyasiga mos kontent rejasi tuz. O'zbek tilida (lotin).
FAQAT JSON: {"items":[{"day":1,"time":"HH:MM","title":"...","format":"reels|post|story","hook":"birinchi 3 soniya jumlasi","caption":"post matni, 300 belgigacha"}]}
Kuniga 1 ta element. Real, aniq, takrorlanmaydigan g'oyalar. Narx, kafolat, daromad haqida to'qima va'da berma."""


def _load():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"plans": {}}


def _save(d):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(PATH + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(PATH + ".tmp", PATH)


def parse_items(raw, days):
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        items = json.loads(m.group(0)).get("items")
    except Exception:
        return None
    out = []
    for it in (items or [])[:days]:
        if not isinstance(it, dict):
            continue
        t = str(it.get("time") or "19:00")
        out.append({"day": int(it.get("day") or len(out) + 1), "time": t if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) else "19:00",
                    "title": str(it.get("title") or "")[:120], "format": it.get("format") if it.get("format") in ("reels", "post", "story") else "reels",
                    "hook": str(it.get("hook") or "")[:200], "caption": str(it.get("caption") or "")[:400], "status": "idea"})
    return out or None


def generate(request, days, facts, caller):
    days = 7 if days == 7 else 1
    user = "XOTIRA:\n%s\n\nSO'ROV: %s\nKUNLAR: %d" % ("\n".join("- " + f for f in facts) or "(yo'q)", request[:600], days)
    items = parse_items(caller(SYSTEM, user), days)
    if not items:
        return None
    d = _load()
    pid = "P%03d" % (len(d["plans"]) + 1)
    d["plans"][pid] = {"id": pid, "days": days, "items": items, "status": "draft", "ts": time.time()}
    _save(d)
    return d["plans"][pid]


def render(plan):
    lines = ["📅 %s kunlik reja (%s):" % (plan["days"], plan["id"])]
    for it in plan["items"]:
        lines.append("%d-kun %s · %s · %s\n   ⚡ %s" % (it["day"], it["time"], it["format"], it["title"], it["hook"]))
    return "\n".join(lines)


def decide(pid, ok):
    d = _load()
    p = d["plans"].get(pid)
    if not p or p["status"] != "draft":
        return None
    p["status"] = "approved" if ok else "rejected"
    _save(d)
    return p


def get(pid):
    return _load()["plans"].get(pid)
