# -*- coding: utf-8 -*-
"""Ko'prik kalitlari (FAQAT egasi, o'z Cloudflare'ida ishga tushiradi). Kalit ekranga CHIQARILMAYDI:
real-emas, `bridge_keys/<id>.key` faylga yoziladi (gitignore) — o'quvchining .env ga MEDIA_BRIDGE_KEY sifatida qo'yiladi.
  python setup/bridge_keys.py create <student-id>     # yangi kalit
  python setup/bridge_keys.py revoke <student-id>     # kalitni o'chirish (kalit fayli kerak)"""
import hashlib
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "cloudflare" / "bridge"
KEYDIR = ROOT / "bridge_keys"


def _wr(*a):
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    return subprocess.run([npx, "--yes", "wrangler", "kv", "key", *a, "--binding=KEYS", "--remote"], cwd=str(BRIDGE),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def main(argv):
    if len(argv) != 3 or argv[1] not in ("create", "revoke") or not re.fullmatch(r"[a-z0-9-]{1,32}", argv[2]):
        print(__doc__); return 2
    cmd, sid = argv[1], argv[2]
    KEYDIR.mkdir(exist_ok=True)
    f = KEYDIR / (sid + ".key")
    if cmd == "create":
        if f.exists():
            print("Bu o'quvchi uchun kalit bor. Avval revoke qiling."); return 1
        key = secrets.token_urlsafe(32)
        r = _wr("put", "k:" + hashlib.sha256(key.encode()).hexdigest(), sid)
        if r.returncode:
            print("XATO: kalit yozilmadi (wrangler kirganmi?)"); return 1
        f.write_text(key, encoding="utf-8")
        print("Kalit yaratildi: %s (ekranga chiqarilmadi)" % f); return 0
    if not f.exists():
        print("Kalit fayli yo'q."); return 1
    r = _wr("delete", "k:" + hashlib.sha256(f.read_text(encoding="utf-8").strip().encode()).hexdigest())
    if r.returncode:
        print("XATO: o'chirilmadi"); return 1
    f.unlink(); print("Kalit o'chirildi: " + sid); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
