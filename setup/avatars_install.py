# -*- coding: utf-8 -*-
"""Ofis rasmlarini Telegramga o'rnatadi. FAQAT o'quvchi rasmlarni ko'rib tasdiqlagandan keyin
(config/company.json -> avatars_approved: true; buni Claude o'zi true QILMAYDI).
Rasmlar: real/avatars/logo.png (guruh rasmi) va real/avatars/<agent>.png (ceo, marketing, creator, seo, sales, it, qa).
Telegram imkoniyati: guruh rasmi = setChatPhoto; topikka alohida rasm yo'q -> muqova xabari + mahkamlash; topik belgisi = tayyor emoji.
Har xodim alohida Telegram akkauntga ega EMAS (shunday ko'rsatilmaydi).
  python setup/avatars_install.py            # reja (hech narsa yuborilmaydi)
  python setup/avatars_install.py install    # o'rnatish (tasdiq bo'lsa)"""
import json
import os
import sys
import uuid
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
AV = ROOT / "real" / "avatars"
STATE = ROOT / "real" / "workspace" / "telegram" / "state.json"
CFG = ROOT / "config" / "company.json"
AGENTS = ["ceo", "marketing", "creator", "seo", "sales", "it", "qa"]
EMOJI = {"ceo": "💼", "marketing": "📣", "creator": "🎬", "seo": "🔍", "sales": "💰", "it": "💻", "qa": "✅"}
LABEL = {"ceo": "AI CEO", "marketing": "Marketing", "creator": "Creator", "seo": "SEO", "sales": "Sales", "it": "IT", "qa": "QA"}


def multipart(fields, file_field, path):
    b = uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode("utf-8"))
    out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"a.png\"\r\nContent-Type: image/png\r\n\r\n" % (b, file_field)).encode())
    out.append(Path(path).read_bytes()); out.append(("\r\n--%s--\r\n" % b).encode())
    return b"".join(out), "multipart/form-data; boundary=" + b


def upload(tg, method, fields, field, path):
    body, ct = multipart(fields, field, path)
    req = urllib.request.Request("%s/bot%s/%s" % (tg.base, tg._token, method), data=body, headers={"Content-Type": ct})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            res = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise RuntimeError("%s: %s" % (method, tg._redact(e)))
    if not res.get("ok"):
        raise RuntimeError("%s: %s" % (method, res.get("description")))
    return res["result"]


def plan():
    have = {a: (AV / (a + ".png")).exists() for a in AGENTS}
    return {"logo": (AV / "logo.png").exists(), "agents": have}


def approved():
    try:
        return bool(json.loads(CFG.read_text(encoding="utf-8")).get("avatars_approved"))
    except Exception:
        return False


def install(tg, send=upload):
    if not approved():
        return "skipped", "o'quvchi rasmlarni hali tasdiqlamagan (avatars_approved)"
    try:                                   # rasm yo'q bo'lsa — bepul, kodda chizamiz (internetsiz, qo'shimcha dastursiz)
        import avatar_gen
        avatar_gen.OUT = AV
        avatar_gen.generate(out=AV, roles=[r for r in AGENTS if not (AV / (r + ".png")).exists()] + ([] if (AV / "logo.png").exists() else ["logo"]))
    except Exception:
        pass
    p = plan()
    if not p["logo"] and not any(p["agents"].values()):
        return "skipped", "rasmlar yo'q (real/avatars/)"
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    posted = st.setdefault("avatars_posted", {})
    done, notes = [], []
    gid = tg.group_id
    if p["logo"] and not posted.get("logo"):
        try:
            send(tg, "setChatPhoto", {"chat_id": gid}, "photo", AV / "logo.png"); posted["logo"] = True; done.append("guruh rasmi")
        except Exception as e:
            notes.append("guruh rasmi o'rnatilmadi (botga «Guruh ma'lumotini o'zgartirish» huquqi kerak): %s" % e)
    icons = {}
    try:
        for s in tg.call("getForumTopicIconStickers") or []:
            icons.setdefault(s.get("emoji"), s.get("custom_emoji_id"))
    except Exception:
        pass
    for tid, t in (st.get("topics") or {}).items():
        a = t.get("agent")
        if a not in AGENTS:
            continue
        if icons.get(EMOJI[a]):
            try:
                tg.call("editForumTopic", {"chat_id": gid, "message_thread_id": int(tid), "icon_custom_emoji_id": icons[EMOJI[a]]})
            except Exception:
                pass
        if p["agents"].get(a) and not posted.get(a):
            try:
                m = send(tg, "sendPhoto", {"chat_id": gid, "message_thread_id": tid, "caption": "%s — shu bo'limning ishchisi (tasvir)" % LABEL[a]}, "photo", AV / (a + ".png"))
                try:
                    tg.call("pinChatMessage", {"chat_id": gid, "message_id": m["message_id"], "disable_notification": True})
                except Exception:
                    notes.append("%s: mahkamlanmadi" % LABEL[a])
                posted[a] = m["message_id"]; done.append(LABEL[a])
            except Exception as e:
                notes.append("%s: %s" % (LABEL[a], e))
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    return ("done" if done or not notes else "error"), "; ".join(["o'rnatildi: " + ", ".join(done)] * bool(done) + notes) or "yangi rasm yo'q"


def main(argv):
    if len(argv) > 1 and argv[1] == "install":
        from aico.telegram_api import Telegram
        s, n = install(Telegram())
        print(s, "-", n); return 0 if s != "error" else 1
    print(json.dumps(plan(), ensure_ascii=False), "| tasdiq:", approved()); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
