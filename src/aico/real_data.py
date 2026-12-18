# -*- coding: utf-8 -*-
"""REAL режими маълумотлари: шаблонлар, текширувчи, тайёрлик ҳолати.

Ҳақиқий бизнес маълумотини фақат ИНСОН киритади (real/data/kb.json ва leads.json). Агентлар уни ўзгартира олмайди.
Бу модул ҳеч қандай маълумот ўйлаб топмайди: шаблонлар фақат бўш жойлардан (__FILL__) иборат.
"""
import json
import shutil
from pathlib import Path

from . import core

FILL = "__FILL__"

KB_TEMPLATE = {
    "_izoh": ("ШАБЛОН. Нусхасини kb.json номи билан сақланг ва __FILL__ ўрнига ҲАҚИҚИЙ маълумотни ёзинг. "
              "status='approved' ни фақат ўзингиз текширганингиздан кейин қўйинг. data_class доим 'real'. "
              "Агентлар фақат approved ва муддати ўтмаган ёзувларни ишлатади."),
    "entries": [
        {"kb_id": "KB-BRAND-VOICE", "section": "brand", "title": "Бренд овози", "content": FILL,
         "data": {"tone": FILL, "language": "ўзбек (кирилл)", "address": "сиз"},
         "status": "draft", "owner": "OWNER", "source": FILL, "version": 1, "valid_until": "2099-12-31",
         "data_class": "real"},
        {"kb_id": "KB-FORBIDDEN-PROMISES", "section": "rules", "title": "Тақиқланган ваъдалар", "content": FILL,
         "data": {"phrases": [FILL]},
         "status": "draft", "owner": "OWNER", "source": FILL, "version": 1, "valid_until": "2099-12-31",
         "data_class": "real"},
        {"kb_id": "KB-COURSE-1", "section": "course", "title": FILL, "content": FILL,
         "data": {"description": FILL, "duration": FILL, "audience": FILL},
         "status": "draft", "owner": "OWNER", "source": FILL, "version": 1, "valid_until": "2099-12-31",
         "data_class": "real"},
        {"kb_id": "KB-PRICE-1", "section": "price", "title": FILL, "content": FILL,
         "data": {"course_id": "KB-COURSE-1", "amount_text": FILL},
         "status": "draft", "owner": "OWNER", "source": FILL, "version": 1, "valid_until": "2099-12-31",
         "data_class": "real"},
    ],
}

LEADS_TEMPLATE = {
    "_izoh": ("ШАБЛОН. Нусхасини leads.json номи билан сақланг. Лидлар шахсий маълумот: файл фақат шу компьютерда қолади. "
              "Агентлар ва LLM фақат 'contact'сиз кўринишни кўради; алоқа маълумотига кириш ҳар сафар сизнинг тасдиғингизни талаб қилади."),
    "leads": [
        {"lead_id": "LEAD-001", "source": FILL, "interest_level": 0, "budget_ok": False, "ready_in_days": 30,
         "notes": FILL, "contact": {"name": FILL, "phone": FILL, "email": FILL}, "data_class": "real"},
    ],
}

README = """REAL ДАВР МАЪЛУМОТЛАРИ
=====================
1. kb.template.json ни kb.json қилиб нусхаланг ва __FILL__ ўрнига ҳақиқий бизнес маълумотини ёзинг.
2. Тайёр бўлганини status='approved' қилинг (фақат СИЗ).
3. Лидлар: leads.template.json ни leads.json қилиб тўлдиринг (ихтиёрий).
4. Текшириш:  python tools/check_real_data.py
5. Панел (REAL) ўзи ҳар сўровда файлларни қайта ўқийди.

Эслатма: билим базаси матни (курс, бренд, нарх) Claude'га (Claude Code обунаси орқали) юборилади.
Лидларнинг алоқа маълумоти (телефон, почта, исм) Claude'га ҲЕЧ ҚАЧОН юборилмайди.
Ташқи каналлар (Telegram, реклама, хабар) ўчирилган: policy.json -> external_channels.
"""


def ensure_real_data(data_dir, repo_policy):
    d = Path(data_dir)
    d.mkdir(parents=True, exist_ok=True)
    (d / "kb.template.json").write_text(json.dumps(KB_TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
    (d / "leads.template.json").write_text(json.dumps(LEADS_TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
    (d / "README.txt").write_text(README, encoding="utf-8")
    if not (d / "kb.json").exists():
        (d / "kb.json").write_text(json.dumps({"entries": []}, ensure_ascii=False, indent=2), encoding="utf-8")
    if not (d / "leads.json").exists():
        (d / "leads.json").write_text(json.dumps({"leads": []}, ensure_ascii=False, indent=2), encoding="utf-8")
    if not (d / "policy.json").exists():
        shutil.copy(repo_policy, d / "policy.json")
    return d


def _walk(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)
    else:
        yield o


def validate_real_data(data_dir):
    """Тайёрлик ҳисоботи. Хатолар ('errors') ишни тўхтатади, огоҳлантиришлар ('warnings') фақат кўрсатилади."""
    d = Path(data_dir)
    res = {"errors": [], "warnings": [], "kb": {}, "leads": {}, "ready_marketing": False, "ready_sales": False,
           "courses": []}
    try:
        kb = json.loads((d / "kb.json").read_text(encoding="utf-8"))["entries"]
    except Exception as e:
        res["errors"].append("kb.json ўқилмади: %s" % e)
        kb = []
    try:
        leads = json.loads((d / "leads.json").read_text(encoding="utf-8"))["leads"]
    except Exception as e:
        res["errors"].append("leads.json ўқилмади: %s" % e)
        leads = []
    today = core.today().isoformat()
    ids, usable = set(), {}
    for e in kb:
        kid = e.get("kb_id", "?")
        if kid in ids:
            res["errors"].append("%s: кб ID такрорланган" % kid)
        ids.add(kid)
        if e.get("data_class") != "real":
            res["errors"].append("%s: data_class='real' бўлиши керак (тест ёзуви REAL'га кирмайди)" % kid)
            continue
        vals = [v for v in _walk(e) if isinstance(v, str)]
        if e.get("status") == "approved":
            if any(FILL in v for v in vals):
                res["errors"].append("%s: 'approved', лекин __FILL__ тўлдирилмаган" % kid)
                continue
            if any("TEST" in v.upper() or "ТЕСТ" in v.upper() for v in vals):
                res["warnings"].append("%s: матнда TEST/ТЕСТ сўзи бор (REAL'да бўлмаслиги керак)" % kid)
            if e.get("valid_until") and e["valid_until"] < today:
                res["warnings"].append("%s: муддати ўтган (%s)" % (kid, e["valid_until"]))
                continue
            usable[kid] = e
    sec = lambda s: [e for e in usable.values() if e.get("section") == s]
    res["kb"] = {"jami": len(kb), "ishlatiladigan": len(usable)}
    res["courses"] = [{"kb_id": e["kb_id"], "title": e.get("title")} for e in sec("course")]
    need = []
    if "KB-BRAND-VOICE" not in usable:
        need.append("KB-BRAND-VOICE (бренд овози)")
    if "KB-FORBIDDEN-PROMISES" not in usable:
        need.append("KB-FORBIDDEN-PROMISES (тақиқланган ваъдалар)")
    if not res["courses"]:
        need.append("камида битта тасдиқланган курс/маҳсулот (section='course')")
    res["need_for_marketing"] = need
    res["ready_marketing"] = not need and not res["errors"]
    seen, valid = set(), 0
    for l in leads:
        lid = l.get("lead_id", "?")
        probs = []
        if lid in seen:
            probs.append("такрорланган ID")
        seen.add(lid)
        if l.get("data_class") != "real":
            probs.append("data_class='real' эмас")
        if any(FILL in str(v) for v in _walk(l)):
            probs.append("__FILL__ тўлдирилмаган")
        if not isinstance(l.get("interest_level"), int) or not 0 <= l["interest_level"] <= 5:
            probs.append("interest_level 0..5 бутун сон бўлиши керак")
        if not isinstance(l.get("budget_ok"), bool):
            probs.append("budget_ok true/false бўлиши керак")
        if not isinstance(l.get("ready_in_days"), int):
            probs.append("ready_in_days бутун сон бўлиши керак")
        if not isinstance(l.get("contact"), dict):
            probs.append("contact йўқ")
        if probs:
            res["errors"].append("лид %s: %s" % (lid, "; ".join(probs)))
        else:
            valid += 1
    res["leads"] = {"jami": len(leads), "яроқли": valid}
    res["ready_sales"] = valid > 0 and not any(x.startswith("лид") for x in res["errors"])
    res["external_channels_enabled"] = []
    try:
        pol = json.loads((d / "policy.json").read_text(encoding="utf-8"))
        res["external_channels_enabled"] = sorted(k for k, v in (pol.get("external_channels") or {}).items() if v)
    except Exception:
        res["errors"].append("policy.json ўқилмади")
    if res["external_channels_enabled"]:
        res["warnings"].append("policy.json да канал ёқилган (%s), лекин юбориш адаптери ЙЎҚ: ҳеч нарса юборилмайди"
                               % ", ".join(res["external_channels_enabled"]))
    return res
