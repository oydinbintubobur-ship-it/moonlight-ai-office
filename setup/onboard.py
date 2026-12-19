# -*- coding: utf-8 -*-
"""БИР МАРТАЛИК ОНБОРДИНГ: компания маълумоти ва розиликлар config/company.json га ёзилади, `onboarded: true` қўйилади.
Кейин ўрнатиш қайта СЎРАМАЙДИ (Claude ҳам, скрипт ҳам). Ўзгартириш керак бўлса — шу буйруқни қайта ишлатинг.

  python setup/onboard.py --name "Компания" --description "нима билан шуғулланади" \
      [--consent-public-repo] [--consent-cloudflare] [--consent-autostart]

Розилик флаглари — эганинг АНИҚ «ҳа»си бўлгандагина берилади (булут репоси оммавий бўлади; Cloudflare ҳисобига ўзгартириш киради)."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

P = common.ROOT / "config" / "company.json"


def load():
    if not P.exists():
        import shutil
        shutil.copy(common.ROOT / "config" / "company.example.json", P)
    return json.loads(P.read_text(encoding="utf-8"))


def done():
    try:
        return bool(load().get("onboarded"))
    except Exception:
        return False


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--name"); ap.add_argument("--description")
    ap.add_argument("--consent-public-repo", action="store_true")
    ap.add_argument("--consent-cloudflare", action="store_true")
    ap.add_argument("--consent-autostart", action="store_true")
    ap.add_argument("--consent-install-deps", action="store_true")
    ap.add_argument("--avatars", choices=["code", "elevenlabs", "later"], help="аватар усули: code (бепул, кодда чизилади), elevenlabs (пуллик, сифатли расм), later (кейин)")
    ap.add_argument("--avatars-approved", action="store_true", help="FAQAT o'quvchi rasmlarni ko'rib aniq «ha» degandan keyin")
    a = ap.parse_args(argv)
    c = load()
    if a.name:
        c["company_name"] = a.name.strip()[:80]
    if a.description:
        c["description"] = a.description.strip()[:300]
    if a.avatars:
        c["avatars_mode"] = a.avatars        # ElevenLabs танланса ҳам расм яратишдан олдин нархи кўрсатилиб, алоҳида «ҳа» олинади
    if a.avatars_approved:
        c["avatars_approved"] = True
    cons = c.setdefault("consents", {})
    if a.consent_public_repo:
        cons["public_studio_repo"] = True
    if a.consent_cloudflare:
        cons["cloudflare_account_changes"] = True
    if a.consent_autostart:
        cons["autostart"] = True
    if a.consent_install_deps:
        cons["install_deps"] = True
    if not c.get("onboarded") and not (a.name and a.description):
        print("ХАТО: биринчи марта --name ва --description керак"); return 1
    c["onboarded"] = True
    P.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Онбординг сақланди: %s | розиликлар: %s" % (c["company_name"], {k: v for k, v in cons.items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
