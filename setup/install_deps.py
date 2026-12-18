# -*- coding: utf-8 -*-
"""ЕТИШМАЙДИГАН ДАСТУРЛАРНИ расмий манбадан ўрнатиш (Python, Node.js, Git, FFmpeg, GitHub CLI).

  python setup/install_deps.py            # режа: нима етишмайди ва қайси РАСМИЙ буйруқ билан ўрнатилади (ҳеч нарса ўрнатмайди)
  python setup/install_deps.py --apply    # ўрнатади (Windows: winget, macOS: Homebrew). Эганинг розилиги: onboard --consent-install-deps

Қоидалар: фақат расмий пакет менежерлари (winget/Homebrew) ва расмий пакет ID'лари; `curl | sh`, `irm | iex` йўқ;
Linux'да sudo керак — скрипт буйруқни КЎРСАТАДИ, ўзи ишга туширмайди; Windows'да UAC ойнаси чиқса, ўқувчи «Ҳа» босади.
Ўрнатгандан кейин PATH қайта ўқилади ва текширилади."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

TOOLS = {  # асбоб: (текшириладиган буйруқ, winget ID, brew пакети, apt пакети)
    "python": ("python", "Python.Python.3.12", "python@3.12", "python3"),
    "node": ("node", "OpenJS.NodeJS.LTS", "node", "nodejs npm"),
    "git": ("git", "Git.Git", "git", "git"),
    "ffmpeg": ("ffmpeg", "Gyan.FFmpeg", "ffmpeg", "ffmpeg"),
    "gh": ("gh", "GitHub.cli", "gh", "gh"),
}


def platform_kind():
    return "windows" if sys.platform == "win32" else "macos" if sys.platform == "darwin" else "linux"


def missing():
    fake = [x for x in os.environ.get("MOONLIGHT_FAKE_MISSING", "").split(",") if x]
    out = []
    for name, (cmd, *_r) in TOOLS.items():
        if name == "python":
            continue                                   # Python ҳозир ишлаяпти (бу скрипт)
        if name in fake or not shutil.which(cmd):
            out.append(name)
    return out


def command_for(name, kind):
    cmd, wid, brew, apt = TOOLS[name]
    if kind == "windows":
        return ["winget", "install", "-e", "--id", wid, "--accept-source-agreements", "--accept-package-agreements"]
    if kind == "macos":
        return ["brew", "install", brew]
    return ["sudo", "apt-get", "install", "-y"] + apt.split()


def refresh_path():
    """Windows: янги ўрнатилган дастурлар жорий жараёнга кўриниши учун PATH'ни реестрдан қайта ўқиш."""
    if sys.platform != "win32":
        return
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "[Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')"],
                           capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip():
            os.environ["PATH"] = r.stdout.strip() + ";" + os.environ.get("PATH", "")
    except Exception:
        pass


def plan(only=None):
    kind = platform_kind()
    items = []
    for name in (only or missing()):
        c = command_for(name, kind)
        manual = kind == "linux"
        if kind == "windows" and not shutil.which("winget"):
            items.append({"tool": name, "cmd": None, "note": "winget йўқ: Microsoft Store'дан «App Installer»ни янгиланг ёки расмий сайтдан қўлда ўрнатинг"})
            continue
        if kind == "macos" and not shutil.which("brew"):
            items.append({"tool": name, "cmd": None, "note": "Homebrew йўқ: https://brew.sh (расмий сайт) — аввал уни ўрнатинг"})
            continue
        items.append({"tool": name, "cmd": c, "manual": manual, "note": "sudo керак: ўқувчи ўзи ишга туширади" if manual else ""})
    return items


def apply(items, runner=None):
    runner = runner or (lambda c: subprocess.run(c, timeout=1800).returncode)
    res = []
    for it in items:
        if not it.get("cmd") or it.get("manual"):
            res.append((it["tool"], "manual", it.get("note") or " ".join(it.get("cmd") or [])))
            continue
        rc = runner(it["cmd"])
        res.append((it["tool"], "ok" if rc == 0 else "fail", "rc=%s" % rc))
    refresh_path()
    return res


def main(argv=None):
    a = set(argv if argv is not None else sys.argv[1:])
    items = plan()
    if not items:
        print("Ҳамма керакли дастур бор."); return 0
    for it in items:
        print("• %s → %s %s" % (it["tool"], " ".join(it["cmd"]) if it["cmd"] else "—", ("(%s)" % it["note"]) if it["note"] else ""))
    if "--apply" not in a:
        print("Ўрнатиш: python setup/install_deps.py --apply (розилик: onboard --consent-install-deps)"); return 3
    for t, st, note in apply(items):
        print("  %s: %s %s" % (t, st, note))
    still = missing()
    print("Ҳали етишмайди:", ", ".join(still) if still else "йўқ")
    return 0 if not still else 3


if __name__ == "__main__":
    sys.exit(main())
