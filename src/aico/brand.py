# -*- coding: utf-8 -*-
"""Компания номи, тавсифи ва GitHub репо номлари. Ҳаммаси config/company.json дан (ёки .env ўзгарувчиларидан) олинади.
Кодда шахсий маълумот сақланмайди."""
import json
import os

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _cfg():
    for name in ("company.json", "company.example.json"):
        p = os.path.join(_ROOT, "config", name)
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return {}


_c = _cfg()
_g = _c.get("github", {})
COMPANY = os.environ.get("COMPANY_NAME") or _c.get("company_name") or "Moonlight AI"
DESCRIPTION = os.environ.get("COMPANY_DESCRIPTION") or _c.get("description") or "сунъий интеллект курслари ва AI контент"
STUDIO_REPO = os.environ.get("STUDIO_REPO") or _g.get("studio_repo") or "OWNER/moonlight-studio"
CLOUD_REPO = os.environ.get("CLOUD_REPO") or _g.get("cloud_repo") or "OWNER/moonlight-cloud"
PLATFORM_URL = os.environ.get("PLATFORM_URL") or _c.get("platform_url") or ""
