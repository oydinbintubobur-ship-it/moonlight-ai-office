# -*- coding: utf-8 -*-
"""Setup учун умумий ёрдамчилар: ҳолат (қайта бошлаш учун), .env билан хавфсиз ишлаш, логда сирларни яшириш.
Фақат Python stdlib."""
import json
import os
import secrets
import stat
import time
from pathlib import Path

ROOT = Path(os.environ.get("MOONLIGHT_ROOT") or Path(__file__).resolve().parents[1])
STATE_FILE = ROOT / "setup" / ".state.json"
LOG_FILE = ROOT / "setup" / "setup.log"
SECRET_KEYS = ("TOKEN", "PASSPHRASE", "SECRET", "KEY", "VERIFIER")


def read_env(path):
    out = {}
    p = Path(path)
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def all_env():
    e = read_env(ROOT / ".env")
    e.update({k: v for k, v in read_env(ROOT / "cloudflare_keys.env").items()})
    return e


def set_env_value(path, key, value):
    """KEY=value ни .env га ёзади (бошқа қаторларга тегмайди). Фақат эга ўқийди (мумкин бўлса)."""
    p = Path(path)
    lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    done = False
    for i, ln in enumerate(lines):
        if ln.split("=", 1)[0].strip() == key and not ln.strip().startswith("#"):
            lines[i] = "%s=%s" % (key, value)
            done = True
    if not done:
        lines.append("%s=%s" % (key, value))
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
    except Exception:
        pass
    os.replace(tmp, p)


def secret_values():
    """Логда яшириладиган қийматлар (узунлиги ≥ 8)."""
    return [v for k, v in all_env().items() if v and len(v) >= 8 and any(s in k for s in SECRET_KEYS)]


def redact(text):
    t = str(text)
    for v in secret_values():
        t = t.replace(v, "***")
    return t


def log(msg):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), redact(msg)))


def gen_secret(n=24):
    return secrets.token_urlsafe(n)


def gen_passphrase():
    """Телефонда ёзиш осон: 4 гуруҳ, кичик лотин ҳарф ва рақам, дефис билан."""
    alpha = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(alpha) for _ in range(5)) for _ in range(4))


class State:
    def __init__(self, path=None):
        self.path = Path(path or STATE_FILE)
        try:
            self.d = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.d = {"steps": {}}

    def get(self, name):
        return self.d["steps"].get(name, {})

    def set(self, name, status, note=""):
        self.d["steps"][name] = {"status": status, "note": redact(note)[:300], "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def reset(self):
        self.d = {"steps": {}}
        if self.path.exists():
            self.path.unlink()


def ensure_real_workspace():
    """real/workspace белгисини ЭНГ БИРИНЧИ яратади: акс ҳолда бирор модул (Telegram ҳолати, Creator) папкага олдин ёзиб қўйса,
    панелнинг саҳифа-ҳимояси (sandbox_guard) «белгисиз папка» деб ишлашни рад этади. Ҳимоя юмшатилмайди."""
    ws = ROOT / "real" / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    m = ws / "REAL_WORKSPACE.txt"
    if not m.exists():
        m.write_text("REAL ИШ ПАПКАСИ. Ҳақиқий бизнес ҳолати. Автоматик тозаланмайди ва ўчирилмайди.\n", encoding="utf-8")
    return ws


def read_env_json(path):
    import json
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}
