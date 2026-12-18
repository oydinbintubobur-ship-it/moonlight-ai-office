# -*- coding: utf-8 -*-
"""Telegram Bot API: юпқа клиент (фақат стандарт кутубхона).

Хавфсизлик:
- Токен фақат .env дан ўқилади (TELEGRAM_BOT_TOKEN). Кодда, логда, хатода, чиқишда ЧИҚМАЙДИ.
- Бу клиент фақат ўзингиз кўрсатган гуруҳ билан ишлайди (ALLOWED_CHAT). Бошқа чатга юбориш рад этилади.
- Мижозларга хабар юбориш БУ ЕРДА ЙЎҚ: бу фақат бошқарув боти.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TelegramError(Exception):
    pass


def load_env(path=None):
    """.env ни ўқийди. os.environ'га ЁЗМАЙДИ (бошқа жараёнларга ошкор бўлмаслиги учун)."""
    path = path or os.path.join(ROOT, ".env")
    out = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


class Telegram:
    def __init__(self, env=None):
        env = env if env is not None else load_env()
        self._token = env.get("TELEGRAM_BOT_TOKEN", "")
        self.group_id = env.get("TELEGRAM_GROUP_ID", "")
        self.owner_id = env.get("TELEGRAM_OWNER_USER_ID", "")
        self.channel_id = env.get("TELEGRAM_CHANNEL_ID", "")          # ихтиёрий: ўқувчининг ўз канали (пост фақат тасдиқдан кейин)
        self.base = (env.get("TELEGRAM_API_BASE") or os.environ.get("TELEGRAM_API_BASE") or "https://api.telegram.org").rstrip("/")   # синов учун алмаштирилади
        if not self._token:
            raise TelegramError("TELEGRAM_BOT_TOKEN .env да йўқ ёки бўш")

    def _redact(self, s):
        return str(s).replace(self._token, "***") if self._token else str(s)

    def call(self, method, params=None, timeout=35):
        url = "%s/bot%s/%s" % (self.base, self._token, method)
        data = json.dumps(params or {}).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                res = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read().decode("utf-8"))
                raise TelegramError("%s: %s (код %s)" % (method, body.get("description"), body.get("error_code")))
            except (ValueError, KeyError):
                raise TelegramError("%s: HTTP %s" % (method, e.code))
        except Exception as e:  # тармоқ хатоси: токен матнга тушиб қолмасин
            raise TelegramError("%s: %s" % (method, self._redact(e)))
        if not res.get("ok"):
            raise TelegramError("%s: %s" % (method, res.get("description")))
        return res["result"]
