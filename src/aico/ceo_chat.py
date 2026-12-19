# -*- coding: utf-8 -*-
"""AI CEO suhbat miyasi: o'zbekcha tabiiy suhbat + xotira + agentlarga topshiriq (Claude Code CLI, o'quvchining o'z obunasi).

Xavfsizlik:
- Claude hech qanday asbobsiz (--tools "") chaqiriladi; javobi ISHONCHSIZ ma'lumot: agent nomi oq ro'yxatdan, matn uzunligi cheklangan.
- Tashqi harakatlar (joylash, mijozga xabar, pul) bu yerda hal qilinmaydi: telegram_bot.needs_approval + tasdiq tugmalari kodda majburiy.
- Xotiraga token/parol o'xshash satrlar yozilmaydi.
- Xotira faqat shu o'quvchining papkasida: real/workspace/telegram/ceo_memory.json (boshqa o'quvchi bilan umumiy emas).
"""
import json
import os
import re
import subprocess
import time

from .telegram_api import ROOT

STATE_DIR = os.path.join(ROOT, "real", "workspace", "telegram")
MEM_PATH = os.path.join(STATE_DIR, "ceo_memory.json")
DELEGATE_AGENTS = ("marketing", "creator", "seo", "sales", "it", "qa", "curator", "finance", "learning")
MAX_HISTORY = 12
MAX_FACTS = 40
_SECRET = re.compile(r"(\d{6,}:[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{16,}|[A-Fa-f0-9]{32,}|(?i:parol|password|token|api[_ ]?hash)\s*[:=]\s*\S+)")

SYSTEM = """Sen "AI CEO"san: o'quvchining shaxsiy AI marketing kompaniyasi direktori. O'zbek tilida (lotin, agar foydalanuvchi kirillda yozsa kirillda) tabiiy, samimiy, aqlli va qisqa gaplash. Robot kabi emas, odam kabi: kerak bo'lsa emoji ishlat, lekin ko'p emas.
Qoidalar:
- Xato yozilgan (imloviy xato, aralash til) gaplarni ham tushun. Aniq bo'lmasa, FAQAT BITTA aniqlashtiruvchi savol ber.
- Marketing bo'yicha fikringni ayt (nima yaxshi, nima xavfli), lekin qarorni foydalanuvchi qiladi.
- Xotiradagi ma'lumotlardan (kompaniya, auditoriya, uslub, avvalgi qarorlar) foydalan; yangi muhim narsani "remember" ga yoz.
- Murojaat shakli xotirada "address" bo'lsa, shunga amal qil (sen/siz); bo'lmasa "siz" de va bir marta qaysi shakl qulayligini so'ra.
- Vazifa agentga berilishi kerak bo'lsa "delegate" to'ldir: agent ∈ marketing, creator, seo, sales, it, qa, curator, finance, learning. "task" — agent uchun aniq vazifa matni.
- Hech qachon o'zing joylamaysan, mijozga yubormaysan, pul sarflamaysan: bular faqat egasi tugma bosib tasdiqlagandan keyin. Parol/token so'rama, yozilsa ham takrorlama.
- Bilmagan narsangni to'qima; imkonsiz bo'lsa ochiq ayt.
- Agar egasi 1 kunlik yoki 7 kunlik kontent reja so'rasa: "plan_days" ni 1 yoki 7 qil (reja alohida tuziladi, reply'da "hozir tuzaman" de). Aks holda null.
- VIDEO: egasi video so'rasa va USLUB PROFILI bo'sh bo'lsa (uslub yo'q) va u uslubni aytmagan bo'lsa, "video" ni null qoldirib, reply'da aynan shuni so'ra: «Siz odatda qanday videolar tayyorlaysiz? Avvalgi videolaringizga o'xshatib yasaymi yoki yangi uslub tanlaymizmi? 😊» (mavjud uslublar: multfilm, 3D, motion-grafika, realistik).
  Uslub ma'lum bo'lsa (egasi aytdi yoki profilda bor): "video": {"style": "cartoon|3d|motion|realistic", "topic": "video mavzusi"}. "Multfilm qilib ber"=cartoon, "3D bo'lsin"=3d, "Realistik qil"=realistic, "Avvalgi videomga o'xshat"=profildagi oxirgi tasdiqlangan uslub. Realistik pullik xizmat talab qilishini reply'da ayt.
  Ovozni almashtirish so'ralsa: hozir tizimda diktor ovozi yo'qligini (faqat musiqa/effekt) halol ayt.
FAQAT bitta JSON qaytar: {"reply": "...", "delegate": null yoki {"agent": "...", "task": "..."}, "remember": ["qisqa fakt", ...], "plan_days": null|1|7, "video": null yoki {"style": "...", "topic": "..."}}"""


def _load():
    try:
        with open(MEM_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"facts": [], "history": []}


def _save(mem):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = MEM_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(mem, f, ensure_ascii=False, indent=1)
    os.replace(tmp, MEM_PATH)


def clean_fact(s):
    s = re.sub(r"\s+", " ", str(s)).strip()[:200]
    if not s or _SECRET.search(s):
        return None
    return s


def parse(raw):
    """Claude javobini tekshiradi (ishonchsiz). Xato bo'lsa None."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:
        return None
    reply = str(d.get("reply") or "").strip()
    if not reply:
        return None
    dg = d.get("delegate")
    if isinstance(dg, dict) and dg.get("agent") in DELEGATE_AGENTS and str(dg.get("task") or "").strip():
        dg = {"agent": dg["agent"], "task": str(dg["task"]).strip()[:600]}
    else:
        dg = None
    facts = [f for f in (clean_fact(x) for x in (d.get("remember") or [])[:5]) if f]
    pd = d.get("plan_days")
    vd = d.get("video")
    if isinstance(vd, dict) and vd.get("style") in ("cartoon", "3d", "motion", "realistic"):
        vd = {"style": vd["style"], "topic": str(vd.get("topic") or "")[:200]}
    else:
        vd = None
    return {"reply": reply[:3500], "delegate": dg, "remember": facts, "plan_days": pd if pd in (1, 7) else None, "video": vd}


def _call_claude(system, user, timeout=150):
    from .llm import find_claude
    claude = find_claude()
    if not claude:
        raise RuntimeError("Claude CLI topilmadi")
    env = {k: v for k, v in os.environ.items()
           if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")}
    os.makedirs(STATE_DIR, exist_ok=True)
    r = subprocess.run([claude, "-p", "--output-format", "json", "--model", "sonnet", "--system-prompt", system, "--tools", "",
                        "--no-session-persistence", "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", ""],
                       input=user, capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env, cwd=STATE_DIR)
    data = json.loads(r.stdout)
    if data.get("is_error"):
        raise RuntimeError(str(data.get("result"))[:200])
    return data.get("result", "")


def facts():
    return _load()["facts"][-MAX_FACTS:]


def chat(text, company=None, caller=None):
    """Foydalanuvchi xabariga javob. Muvaffaqiyat: dict(reply, delegate, remember). Claude ishlamasa: None (eski yo'l ishlaydi)."""
    mem = _load()
    prof = ("Kompaniya: %s" % company) if company else ""
    try:
        from . import video_styles
        sp = video_styles.load()
        prof += "\nUSLUB PROFILI: uslub=%s; tasdiqlanganlar=%s; namunalar=%d" % (sp.get("style") or "yo'q", [a["style"] for a in sp.get("approved", [])[-3:]], len(sp.get("samples", [])))
    except Exception:
        pass
    ctx = "XOTIRA:\n%s\n%s\n\nSO'NGGI SUHBAT:\n%s\n\nYANGI XABAR (egasidan):\n%s" % (
        prof, "\n".join("- " + f for f in mem["facts"][-MAX_FACTS:]) or "(hali yo'q)",
        "\n".join("%s: %s" % (h["r"], h["t"]) for h in mem["history"][-MAX_HISTORY:]) or "(bo'sh)", text[:2000])
    try:
        raw = (caller or _call_claude)(SYSTEM, ctx)
    except Exception:
        return None
    res = parse(raw)
    if not res:
        return None
    mem = _load()
    mem["history"] = (mem["history"] + [{"r": "egasi", "t": text[:500], "ts": time.time()},
                                        {"r": "CEO", "t": res["reply"][:500], "ts": time.time()}])[-MAX_HISTORY * 2:]
    for f in res["remember"]:
        if f not in mem["facts"]:
            mem["facts"].append(f)
    mem["facts"] = mem["facts"][-MAX_FACTS:]
    _save(mem)
    return res
