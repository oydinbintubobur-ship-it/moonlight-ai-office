# -*- coding: utf-8 -*-
"""Zaxira va rollback: yangi kod/integratsiyadan OLDIN chaqiriladi.
  python setup/backup.py create [izoh]    # kod + config + xotira (SIRLARSIZ: .env, *.session, tokenlar kirmaydi)
  python setup/backup.py list
  python setup/backup.py rollback [nom]   # oxirgi (yoki ko'rsatilgan) zaxiraga qaytaradi; avval joriy holat 'pre-rollback' sifatida saqlanadi
Sirlar (.env, real/secrets) zaxiraga KIRMAYDI va rollback ularga TEGMAYDI."""
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT.parent / (ROOT.name + "-backups")
SKIP_DIRS = {"node_modules", ".pylib", "__pycache__", "studio_repo", ".git", "runtime"}
SKIP_PATHS = ("real/secrets",)
SKIP_NAMES = {".env", "cloudflare_keys.env"}
SKIP_SUFFIX = (".session", ".mp4", ".mov", ".ogg")


def _skip(rel: Path):
    s = rel.as_posix()
    if set(rel.parts) & SKIP_DIRS or s.startswith(SKIP_PATHS) or rel.name in SKIP_NAMES or rel.suffix in SKIP_SUFFIX:
        return True
    return False


def create(note="manual"):
    DEST.mkdir(exist_ok=True)
    name = "%s-%s.tgz" % (time.strftime("%Y%m%d-%H%M%S"), "".join(c for c in note if c.isalnum() or c in "-_")[:30] or "b")
    out = DEST / name
    n = 0
    with tarfile.open(out, "w:gz") as t:
        for p in sorted(ROOT.rglob("*")):
            rel = p.relative_to(ROOT)
            if p.is_file() and not _skip(rel):
                t.add(p, arcname=rel.as_posix()); n += 1
    print("zaxira: %s (%d fayl)" % (out, n))
    return out


def lst():
    return sorted(DEST.glob("*.tgz")) if DEST.exists() else []


def rollback(name=None):
    items = [b for b in lst() if "pre-rollback" not in b.name] if not name else [b for b in lst() if b.name.startswith(name) or b.name == name]
    if not items:
        raise SystemExit("zaxira topilmadi")
    target = items[-1]
    create("pre-rollback")
    with tarfile.open(target) as t:
        for m in t.getmembers():
            if m.name.startswith(("/", "..")) or ".." in Path(m.name).parts or _skip(Path(m.name)):
                continue          # xavfsiz yechish: yo'lni chiqarmaydi, sirlarga tegmaydi
            t.extract(m, ROOT)
    print("qaytarildi:", target.name)


if __name__ == "__main__":
    a = sys.argv[1:] or ["list"]
    if a[0] == "create":
        create(a[1] if len(a) > 1 else "manual")
    elif a[0] == "rollback":
        rollback(a[1] if len(a) > 1 else None)
    else:
        for b in lst():
            print(b.name)
