# -*- coding: utf-8 -*-
"""O'quvchi uchun rejim tanlash va SERVERGA o'rnatish (SSH, faqat kalit orqali).
  python setup/student_install.py mode pc                      # kompyuter rejimi (hozirgi tizim)
  python setup/student_install.py mode server user@host        # server rejimi: config/deploy.json ga yoziladi
  python setup/student_install.py server-check                 # SSH orqali serverni tekshiradi (hech narsa o'zgartirmaydi)
  python setup/student_install.py server-plan                  # nima qilinishini ko'rsatadi (--dry-run)
  python setup/student_install.py server-install               # kodni nusxalaydi + systemd xizmatlarini o'rnatadi
Xavfsizlik: parol bilan SSH yo'q (BatchMode), sirlar (.env, sessiya) serverga FAQAT o'quvchi tasdiqlagandan keyin --with-secrets bilan
ssh orqali ko'chiriladi; GitHub/Cloudflare tokenlari serverga yuborilmaydi. Claude obunasi: o'quvchi serverda `claude` ga O'Z hisobi bilan
kiradi (boshqa odamning tokeni ko'chirilmaydi)."""
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "config" / "deploy.json"
HOST_RE = re.compile(r"^[A-Za-z0-9_.-]+@[A-Za-z0-9_.:-]+$")
REMOTE_DIR = "ai-office"

UNIT_BOT = """[Unit]
Description=AI Office Telegram bot (%(name)s)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=%%h/{d}
ExecStart=/usr/bin/python3 -m aico.telegram_bot run
Environment=PYTHONPATH=%%h/{d}/src
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
""".format(d=REMOTE_DIR)


def load():
    try:
        return json.loads(CFG.read_text(encoding="utf-8"))
    except Exception:
        return {"mode": None}


def save(d):
    CFG.parent.mkdir(exist_ok=True)
    CFG.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def ssh_base(host):
    if not HOST_RE.match(host):
        raise SystemExit("host noto'g'ri (foydalanuvchi@manzil)")
    return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=accept-new", host]


def server_check(host, run=subprocess.run):
    cmd = "uname -sr; python3 --version; (node -v || echo node:yoq); (claude --version || echo claude:yoq); (ffmpeg -version | head -1 || echo ffmpeg:yoq); systemctl --user --version | head -1; df -h ~ | tail -1"
    r = run(ssh_base(host) + [cmd], capture_output=True, text=True, timeout=60)
    return r.returncode, (r.stdout + r.stderr).strip()


def plan(host):
    return ["1. SSH tekshiruv (kalit bilan, parolsiz)",
            "2. Zaxira: server tomonida mavjud ~/%s bo'lsa ~/%s.bak-<vaqt> ga ko'chiriladi" % (REMOTE_DIR, REMOTE_DIR),
            "3. Kod nusxalanadi (tar orqali ssh): src/, setup/, config/, prompts/, skills/, ... (sirlarsiz, node_modules/.pylib/video yo'q)",
            "4. ~/.config/systemd/user/ai-office-bot.service yoziladi, `loginctl enable-linger` (kompyuter o'chiq bo'lsa ham ishlaydi), xizmat yoqiladi",
            "5. O'quvchi serverda BIR MARTA `claude` ga o'z hisobi bilan kiradi (sizdan boshqa narsa so'ralmaydi)",
            "6. .env: faqat o'quvchi tasdiqlasa va --with-secrets bilan (bot tokeni/guruh ID); Claude/GitHub/Cloudflare tokenlari yuborilmaydi"]


def build_tar_cmd():
    ex = ["node_modules", ".pylib", "__pycache__", "studio_repo", ".git", "runtime", "real", ".env", "cloudflare_keys.env", "*.session", "*.mp4"]
    return ["tar", "--force-local", "-czf", "-"] + sum([["--exclude=" + e] for e in ex], []) + ["-C", str(ROOT), "."]


def server_install(host, with_secrets=False, dry=True, run=subprocess.run):
    steps = plan(host)
    if dry:
        return steps
    rc, out = server_check(host, run)
    if rc != 0:
        raise SystemExit("SSH ulanmadi: " + out[:300])
    base = ssh_base(host)
    run(base + ["[ -d ~/{d} ] && mv ~/{d} ~/{d}.bak-$(date +%s); mkdir -p ~/{d} ~/.config/systemd/user".format(d=REMOTE_DIR)], check=True, timeout=60)
    tar = subprocess.Popen(build_tar_cmd(), stdout=subprocess.PIPE)
    run(base + ["tar -xzf - -C ~/%s" % REMOTE_DIR], stdin=tar.stdout, check=True, timeout=600)
    unit = UNIT_BOT % {"name": host.split("@")[0]}
    run(base + ["cat > ~/.config/systemd/user/ai-office-bot.service"], input=unit, text=True, check=True, timeout=60)
    run(base + ["loginctl enable-linger $USER; systemctl --user daemon-reload"], check=True, timeout=60)
    if with_secrets:
        env = ROOT / ".env"
        if not env.exists():
            raise SystemExit(".env yo'q: avval `python setup/bootstrap.py run` ni bajaring (Telegram qadamigacha).")
        keep = [l for l in env.read_text(encoding="utf-8").splitlines()
                if l.split("=", 1)[0] in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_GROUP_ID", "TELEGRAM_OWNER_USER_ID", "TELEGRAM_CHANNEL_ID")]
        run(base + ["umask 077; cat > ~/%s/.env" % REMOTE_DIR], input="\n".join(keep) + "\n", text=True, check=True, timeout=60)
    return steps + ["TAYYOR: serverda `claude` ga kiring, so'ng: systemctl --user enable --now ai-office-bot"]


def main(a):
    if not a:
        print(__doc__); return 0
    if a[0] == "mode":
        if a[1] == "pc":
            save({"mode": "pc"}); print("rejim: kompyuter")
        elif a[1] == "server" and len(a) > 2:
            ssh_base(a[2]); save({"mode": "server", "host": a[2]}); print("rejim: server", a[2])
        else:
            raise SystemExit("mode pc | mode server user@host")
        return 0
    d = load()
    if a[0] in ("server-check", "server-plan", "server-install"):
        if d.get("mode") != "server":
            raise SystemExit("avval: mode server user@host")
        if a[0] == "server-check":
            rc, out = server_check(d["host"]); print(out); return rc
        dry = a[0] == "server-plan" or "--dry-run" in a
        for s in server_install(d["host"], "--with-secrets" in a, dry):
            print(s)
        return 0
    print(__doc__); return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
