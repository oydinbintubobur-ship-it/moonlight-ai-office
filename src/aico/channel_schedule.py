# -*- coding: utf-8 -*-
"""Tasdiqlangan postni Telegram KANALIGA belgilangan vaqtda joylash: Telegramning o'z rejalashtirishi (schedule_date, MTProto).
Post Telegram serverida turadi: kompyuter/server o'chiq bo'lsa ham vaqtida chiqadi.
Xavfsizlik: faqat egasi aniq tasdiqlagan (approved_by_owner=True) post; bir xil post ikki marta rejalashtirilmaydi (kalit); xato bo'lsa
3 marta qayta uriniladi, keyin egasiga ogohlantirish. Sender tashqaridan beriladi (testda soxta)."""
import datetime
import hashlib
import json
import os
import time

from .telegram_api import ROOT

STATE_DIR = os.path.join(ROOT, "real", "workspace", "telegram")
LEDGER = os.path.join(STATE_DIR, "scheduled.jsonl")


def key_of(channel, when_iso, text, media=None):
    return hashlib.sha256(("%s|%s|%s|%s" % (channel, when_iso, text, media or "")).encode("utf-8")).hexdigest()[:24]


def _ledger():
    if not os.path.exists(LEDGER):
        return []
    with open(LEDGER, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _append(rec):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def schedule(channel, when, text, sender, media=None, approved_by_owner=False, alert=None, retries=3, sleep=time.sleep):
    """when: aware datetime (kelajakda). Natija: dict(status). Statuslar: scheduled | duplicate | refused | failed."""
    if not approved_by_owner:
        return {"status": "refused", "why": "egasi tasdiqlamagan"}
    if when <= datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=60):
        return {"status": "refused", "why": "vaqt kelajakda bo'lishi kerak (kamida 1 daqiqa)"}
    k = key_of(channel, when.isoformat(), text, media)
    if any(r["key"] == k and r["status"] == "scheduled" for r in _ledger()):
        return {"status": "duplicate", "key": k}
    err = None
    for i in range(retries):
        try:
            mid = sender(channel, when, text, media)
            _append({"key": k, "status": "scheduled", "when": when.isoformat(), "channel": channel, "msg_id": mid, "ts": time.time()})
            return {"status": "scheduled", "key": k, "msg_id": mid}
        except Exception as e:
            err = str(e)[:150]
            sleep(2 ** i)
    _append({"key": k, "status": "failed", "when": when.isoformat(), "err": err, "ts": time.time()})
    if alert:
        alert("⚠️ Postni rejalashtirib bo'lmadi (3 urinish). Sabab: %s. Hech narsa chiqmadi, qayta urinib ko'rishimni ayting." % err)
    return {"status": "failed", "err": err}


def telethon_sender(env):
    """Haqiqiy yuboruvchi: egasining MTProto sessiyasi bilan. Sirlar faqat .env va real/secrets dan."""
    def send(channel, when, text, media=None):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "setup", ".pylib"))
        from telethon.sync import TelegramClient
        sess = os.path.join(ROOT, "real", "secrets", "tg_user")
        with TelegramClient(sess, int(env["TELEGRAM_API_ID"]), env["TELEGRAM_API_HASH"]) as c:
            m = c.send_message(int(channel), text, file=media, schedule=when)
            return m.id
    return send
