# -*- coding: utf-8 -*-
"""AUTO-DIAGNOSIS: компьютер, дастурлар, аккаунтлар ва рухсатларни текширади, ХАВФСИЗ муаммоларни ўзи тузатади.

  python setup/doctor.py            # жадвал
  python setup/doctor.py --json     # машина ўқийдиган
  python setup/doctor.py --fix      # хавфсиз тузатишлар (папка, .env нусхаси, npm ci lock'дан, белги файл)
  python setup/doctor.py --net      # + Telegram getMe, GitHub, Cloudflare токен текшируви (расмий API'лар)

ТУЗАТМАЙДИ (эгага аниқ буйруқ беради): дастур ўрнатиш, тизим созламаси, администратор, пуллик хизмат, аккаунт рухсати.
Сир қийматлари ҳеч қачон чиқарилмайди."""
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

ROOT = common.ROOT
OK, WARN, FAIL, INFO = "ok", "warn", "fail", "info"
HOW = {
    "node": "Node.js 20+ LTS: https://nodejs.org (Windows: winget install OpenJS.NodeJS.LTS)",
    "ffmpeg": "FFmpeg: Windows: winget install Gyan.FFmpeg | macOS: brew install ffmpeg | Linux: sudo apt install ffmpeg",
    "git": "git: https://git-scm.com",
    "claude": "Claude Code: https://claude.com/claude-code (obuna билан кириш)",
    "gh": "GitHub CLI: https://cli.github.com, сўнг: gh auth login -s workflow",
}


def run(args, timeout=30):
    try:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           shell=(os.name == "nt"))
        return r.returncode, common.redact((r.stdout or "") + (r.stderr or "")).strip()
    except Exception as e:
        return 1, str(e)[:120]


def row(rows, area, name, status, note="", fix=""):
    rows.append({"area": area, "name": name, "status": status, "note": note, "fix": fix})


def check(net=False, fix=False):
    rows, fixed = [], []
    # --- компьютер
    row(rows, "компьютер", "тизим", INFO, "%s %s, Python %s" % (platform.system(), platform.release(), platform.python_version()))
    row(rows, "компьютер", "Python 3.10+", OK if sys.version_info >= (3, 10) else FAIL, "", "Python 3.10+: https://python.org")
    free = shutil.disk_usage(str(ROOT)).free / 1e9
    row(rows, "компьютер", "бўш жой (рендер учун ≥3 ГБ)", OK if free >= 3 else WARN, "%.1f ГБ" % free)
    # --- дастурлар
    for t, need in (("node", True), ("npm", True), ("ffmpeg", True), ("ffprobe", True), ("git", True), ("gh", False)):
        p = shutil.which(t)
        if p:
            rc, v = run([t, "--version"] if t != "ffmpeg" and t != "ffprobe" else [t, "-version"])
            row(rows, "дастур", t, OK, (v.splitlines() or [""])[0][:60])
        else:
            row(rows, "дастур", t, FAIL if need else WARN, "топилмади" + ("" if need else " (ихтиёрий: мантиқий ЛЛМ учун claude керак)"), HOW.get(t, HOW.get("node") if t == "npm" else ""))
    if shutil.which("node"):
        rc, v = run(["node", "-v"])
        try:
            major = int(v.strip().lstrip("v").split(".")[0])
            row(rows, "дастур", "Node 20+", OK if major >= 20 else FAIL, v.strip(), HOW["node"])
        except Exception:
            pass
    # Claude Code: PATH'даги `claude` синиқ бўлиши мумкин (мас. "native binary not installed"), шунинг учун иш билан текширилади
    cl = None
    rc, v = run(["claude", "--version"]) if shutil.which("claude") else (1, "")
    if rc == 0 and "Claude Code" in v:
        cl = "PATH: " + v.splitlines()[0][:40]
    else:
        try:
            sys.path.insert(0, str(ROOT / "src"))
            from aico.llm import find_claude
            p = find_claude()
            cl = ("топилди: " + os.path.basename(os.path.dirname(os.path.dirname(p)))) if p else None
        except Exception:
            cl = None
    row(rows, "аккаунт", "Claude Code ишлайди", OK if cl else WARN, cl or "ишлайдиган claude топилмади (LLM агентлар қоидага асосланган режимда қолади)", "" if cl else HOW["claude"])
    # --- файллар (хавфсиз тузатиш мумкин)
    for rel, src in ((".env", ".env.example"), ("cloudflare_keys.env", "cloudflare_keys.env.example"), ("config/company.json", "config/company.example.json")):
        if (ROOT / rel).exists():
            row(rows, "файл", rel, OK)
        elif fix and (ROOT / src).exists():
            shutil.copy(ROOT / src, ROOT / rel); fixed.append(rel + " яратилди"); row(rows, "файл", rel, OK, "тузатилди")
        else:
            row(rows, "файл", rel, WARN, "йўқ", "python setup/doctor.py --fix")
    if (ROOT / "real" / "workspace" / "REAL_WORKSPACE.txt").exists():
        row(rows, "файл", "REAL иш папкаси белгиси", OK)
    elif fix:
        common.ensure_real_workspace(); fixed.append("REAL белгиси"); row(rows, "файл", "REAL иш папкаси белгиси", OK, "тузатилди")
    else:
        row(rows, "файл", "REAL иш папкаси белгиси", WARN, "йўқ (панел ишга тушмайди)", "python setup/doctor.py --fix")
    for d in ("creator/remotion", "setup"):
        ok = (ROOT / d / "node_modules").exists()
        if not ok and fix and shutil.which("npm") and (ROOT / d / "package-lock.json").exists():
            ok = subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=str(ROOT / d), capture_output=True, shell=(os.name == "nt"), timeout=900).returncode == 0
            if ok:
                fixed.append("npm ci " + d)
        row(rows, "файл", "node_modules (%s)" % d, OK if ok else WARN, "" if ok else "ўрнатилмаган", "python setup/doctor.py --fix")
    # --- сирлар (фақат БОР/ЙЎҚ)
    env, cf = common.read_env(ROOT / ".env"), common.read_env(ROOT / "cloudflare_keys.env")
    allv = dict(cf); allv.update(env)
    for k, area in (("TELEGRAM_BOT_TOKEN", "telegram"), ("TELEGRAM_GROUP_ID", "telegram"), ("TELEGRAM_OWNER_USER_ID", "telegram"),
                    ("STUDIO_PASSPHRASE", "булут"), ("CLOUDFLARE_API_TOKEN", "булут"), ("GH_DISPATCH_TOKEN", "булут")):
        row(rows, area, k, OK if allv.get(k) else WARN, "қўйилган" if allv.get(k) else "бўш", ("bootstrap ўзи яратади" if k == "STUDIO_PASSPHRASE" else "эга ўзи қўяди: .env / cloudflare_keys.env") if not allv.get(k) else "")
    # --- овоз (локал, бепул)
    import importlib.util as u
    has_w = bool(u.find_spec("faster_whisper")) or bool(shutil.which("whisper"))
    row(rows, "овоз", "локал овоздан-матнга (бепул)", OK if has_w else WARN, "" if has_w else "ўрнатилмаган (ихтиёрий)", "pip install faster-whisper  (ихтиёрий, бепул)")
    # --- GitHub
    if shutil.which("gh"):
        rc, out = run(["gh", "auth", "status"])
        logged = rc == 0
        row(rows, "аккаунт", "GitHub кирган", OK if logged else WARN, "" if logged else "кирилмаган", "gh auth login -s workflow")
        if logged:
            row(rows, "аккаунт", "GitHub 'workflow' рухсати", OK if "workflow" in out else WARN, "" if "workflow" in out else "йўқ: булут репоси ишчи жараёнларини юклаб бўлмайди", "gh auth refresh -s workflow")
    # --- тармоқ текширувлари (фақат расмий хизматлар)
    if net:
        tok = allv.get("TELEGRAM_BOT_TOKEN")
        if tok:
            try:
                r = json.loads(urllib.request.urlopen("https://api.telegram.org/bot%s/getMe" % tok, timeout=15).read())
                row(rows, "telegram", "бот токени ишлайди", OK if r.get("ok") else FAIL, "@" + r.get("result", {}).get("username", ""))
                w = json.loads(urllib.request.urlopen("https://api.telegram.org/bot%s/getWebhookInfo" % tok, timeout=15).read())["result"]
                row(rows, "telegram", "webhook", INFO, "ўрнатилган: polling'га халақит беради" if w.get("url") else "йўқ (бот polling'да ишлайди — тўғри)")
            except Exception as e:
                row(rows, "telegram", "бот токени ишлайди", FAIL, common.redact(str(e))[:100])
        cft = allv.get("CLOUDFLARE_API_TOKEN")
        if cft:
            try:
                rq = urllib.request.Request("https://api.cloudflare.com/client/v4/user/tokens/verify", headers={"Authorization": "Bearer " + cft})
                r = json.loads(urllib.request.urlopen(rq, timeout=15).read())
                row(rows, "булут", "Cloudflare токени ишлайди", OK if r.get("success") else FAIL)
            except Exception as e:
                row(rows, "булут", "Cloudflare токени ишлайди", FAIL, common.redact(str(e))[:100])
    return rows, fixed


def main(argv=None):
    a = set(argv if argv is not None else sys.argv[1:])
    rows, fixed = check(net="--net" in a, fix="--fix" in a)
    bad = [r for r in rows if r["status"] == FAIL]
    warn = [r for r in rows if r["status"] == WARN]
    if "--json" in a:
        print(json.dumps({"rows": rows, "fixed": fixed, "fail": len(bad), "warn": len(warn)}, ensure_ascii=False))
    else:
        sym = {OK: "✔", WARN: "⚠", FAIL: "✖", INFO: "·"}
        for r in rows:
            print("%s %-9s %-42s %s%s" % (sym[r["status"]], r["area"], r["name"], r["note"], ("  → " + r["fix"]) if r["fix"] and r["status"] != OK else ""))
        if fixed:
            print("Тузатилди:", "; ".join(fixed))
        print("ЖАМИ: хато %d, огоҳлантириш %d" % (len(bad), len(warn)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
