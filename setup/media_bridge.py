# -*- coding: utf-8 -*-
"""Videoni ochiq havolaga aylantiradi: o'quvchi kaliti bilan ko'prik xizmatiga yuboradi (GitHub tokeni o'quvchida YO'Q).
.env: MEDIA_BRIDGE_URL, MEDIA_BRIDGE_KEY. Instagramga joylash bu modulda EMAS (faqat havola).
Ishlatish (Claude, o'quvchining tasdig'idan keyin):  python setup/media_bridge.py upload <video.mp4>"""
import os
import re
import urllib.error
import urllib.request

MAX_BYTES = 50 * 1024 * 1024
URL_RE = re.compile(r"^https://[A-Za-z0-9./_\-]+$")


class BridgeError(Exception):
    pass


def configured(env):
    return bool(env.get("MEDIA_BRIDGE_URL") and env.get("MEDIA_BRIDGE_KEY"))


def upload(path, env, timeout=180, opener=None):
    base, key = (env.get("MEDIA_BRIDGE_URL") or "").rstrip("/"), env.get("MEDIA_BRIDGE_KEY") or ""
    if not base or not key:
        raise BridgeError("Ko'prik ulanmagan (MEDIA_BRIDGE_URL / MEDIA_BRIDGE_KEY yo'q).")
    size = os.path.getsize(path)
    if size > MAX_BYTES:
        raise BridgeError("Video 50 MB dan katta.")
    with open(path, "rb") as f:
        data = f.read()
    req = urllib.request.Request(base + "/upload", data=data, method="POST",
                                 headers={"x-student-key": key, "content-type": "video/mp4", "user-agent": "MoonlightOffice/1.0"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise BridgeError({401: "Kalit yaroqsiz.", 413: "Video juda katta.", 415: "Faqat MP4.", 429: "Bugungi limit tugadi."}.get(e.code, "Ko'prik xatosi (%s)." % e.code))
    except Exception:
        raise BridgeError("Ko'prikka ulanib bo'lmadi.")
    import json
    url = (json.loads(body) or {}).get("url", "")
    if not URL_RE.match(url):
        raise BridgeError("Ko'prik noto'g'ri javob berdi.")
    return url


def _load_env():
    env = {}
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
    try:
        for line in open(p, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                env[k] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3 or sys.argv[1] != "upload":
        print(__doc__); sys.exit(2)
    try:
        print(upload(sys.argv[2], _load_env()))
    except BridgeError as e:
        print("XATO: %s" % e); sys.exit(1)
