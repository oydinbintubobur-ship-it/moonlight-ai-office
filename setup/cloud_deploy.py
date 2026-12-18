# -*- coding: utf-8 -*-
"""Булут автоматлаштириши ва веб-платформа: GitHub studio репо + Cloudflare Worker (cron + PWA + D1).
`--dry-run`: ҳеч нарса бажарилмайди, фақат режа кўрсатилади (сирлар ***). Ҳақиқий режимда:
  • сирлар фақат stdin орқали узатилади (буйруқ сатрида ва логда йўқ);
  • ошкор (public) репо ва Cloudflare аккаунт ўзгаришлари фақат config/company.json да эгасининг розилиги (consents) бўлса бажарилади."""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

WRANGLER = ["npx", "--yes", "wrangler@4.176.0"]          # версия қотирилган (авто-янгиланиш йўқ)
D1_NAME = "moonlight-scheduler"
SALT = b"moonlight-login-v1"


def login_verifier(passphrase):
    """Worker кутадиган текширув қиймати: PBKDF2-SHA256, 100 000 итерация, 32 байт, base64."""
    return base64.b64encode(hashlib.pbkdf2_hmac("sha256", passphrase.strip().encode("utf-8"), SALT, 100000, 32)).decode()


def load_cfg():
    p = common.ROOT / "config" / "company.json"
    if not p.exists():
        p = common.ROOT / "config" / "company.example.json"
    return json.loads(p.read_text(encoding="utf-8"))


class Runner:
    def __init__(self, dry, env):
        self.dry, self.env, self.plan = dry, env, []

    def run(self, args, stdin=None, cwd=None, extra_env=None, desc=""):
        self.plan.append("%s: %s%s" % (desc or "run", " ".join(args), "  (stdin: ***)" if stdin else ""))
        if self.dry:
            return 0, ""
        e = dict(os.environ)
        e.update({"WRANGLER_SEND_METRICS": "false", "WRANGLER_HIDE_BANNER": "true", "CI": "1"})
        e.update(extra_env or {})
        r = subprocess.run(args, input=stdin, capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=e, timeout=600,
                           shell=(os.name == "nt"))
        out = common.redact((r.stdout or "") + (r.stderr or ""))
        common.log("%s -> rc=%s" % (desc or args[0], r.returncode))
        return r.returncode, out


def deploy(dry=True):
    """Қайтаради (status, note, plan)."""
    env = common.all_env()
    cfg = load_cfg()
    cons = cfg.get("consents", {})
    if not env.get("STUDIO_PASSPHRASE") and not dry:
        return "error", "STUDIO_PASSPHRASE бўш: аввал `bootstrap.py run --only config`", []
    if not dry:
        need = [c for c in ("public_studio_repo", "cloudflare_account_changes") if not cons.get(c)]
        if need:
            return "waiting_user", "config/company.json → consents: %s = true қилинг (эгасининг розилиги)" % ", ".join(need), []
    r = Runner(dry, env)
    gh = shutil.which("gh") or "gh"
    owner = "OWNER"
    if not dry:
        rc, out = r.run([gh, "api", "user", "-q", ".login"], desc="GitHub логин")
        if rc != 0:
            return "waiting_user", "GitHub'га кирилмаган: `gh auth login` (браузерда ўзингиз кирасиз)", r.plan
        owner = out.strip()
        rc2, st = r.run([gh, "auth", "status"], desc="gh рухсатлари")
        if "workflow" not in st:
            return "waiting_user", "GitHub'га workflow рухсати керак (Actions файлларини юклаш учун): эга `gh auth refresh -s workflow` ни ўзи ишга туширади (браузерда тасдиқлайди)", r.plan
    studio = "%s/%s" % (owner, cfg.get("github", {}).get("studio_repo", "OWNER/moonlight-studio").split("/")[-1])
    sdir = common.ROOT / "studio_repo"
    # 1) studio репо
    if not dry:
        if not (sdir / ".git").exists():
            shutil.copytree(common.ROOT / "cloud_template", sdir, dirs_exist_ok=True)
            idx = sdir / "index.html"
            idx.write_text(idx.read_text(encoding="utf-8").replace("OWNER/moonlight-studio", studio), encoding="utf-8")
    rc, out = r.run([gh, "repo", "view", studio], desc="repo бор-йўқ")
    if dry or rc != 0:
        r.run([gh, "repo", "create", studio, "--public", "--description", "Moonlight AI Studio (шифрланган маълумот)"], desc="studio репо (public, маълумот AES-256-GCM)")
    if not dry:
        for a in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"],
                  ["git", "-c", "user.name=Moonlight AI", "-c", "user.email=noreply@users.noreply.github.com", "commit", "-q", "-m", "Биринчи нусха"],
                  ["git", "remote", "add", "origin", "https://github.com/%s.git" % studio], ["git", "push", "-u", "origin", "main"]):
            if (sdir / ".git").exists() and a[1] == "init":
                continue
            r.run(a, cwd=str(sdir), desc="git " + a[1] if a[0] == "git" else "git")
    else:
        r.plan.append("git init/commit/push → %s (cloud_template дан)" % studio)
    r.run([gh, "secret", "set", "STUDIO_PASSPHRASE", "-R", studio], stdin=env.get("STUDIO_PASSPHRASE", "") if not dry else "***", desc="Actions сири STUDIO_PASSPHRASE")
    # 2) Cloudflare. GitHub токени (фақат studio репо учун) репо яратилгандан КЕЙИН қилинади, шунинг учун бу ерда тўхтаймиз
    if not dry:
        missing = [k for k in ("CLOUDFLARE_API_TOKEN", "GH_DISPATCH_TOKEN") if not env.get(k)]
        if missing:
            return "waiting_user", "studio репо тайёр: %s. Бўш: %s (cloudflare_keys.env га ўзингиз қўйинг; GitHub токени фақат шу репо учун, Actions: Read and write)" % (studio, ", ".join(missing)), r.plan
    sch = common.ROOT / "cloudflare" / "scheduler"
    ce = {"CLOUDFLARE_API_TOKEN": env.get("CLOUDFLARE_API_TOKEN", ""), "CLOUDFLARE_ACCOUNT_ID": env.get("CLOUDFLARE_ACCOUNT_ID", "")}
    rc, out = r.run(WRANGLER + ["d1", "create", D1_NAME], cwd=str(sch), extra_env=ce, desc="D1 база яратиш")
    dbid = None
    if not dry:
        m = re.search(r'database_id"?\s*[:=]\s*"?([0-9a-f-]{36})', out)
        if not m:
            rc, out = r.run(WRANGLER + ["d1", "list", "--json"], cwd=str(sch), extra_env=ce, desc="D1 рўйхат")
            try:
                dbid = next(d["uuid"] for d in json.loads(out[out.index("["):]) if d["name"] == D1_NAME)
            except Exception:
                return "error", "D1 id топилмади: " + out[-200:], r.plan
        else:
            dbid = m.group(1)
        t = (sch / "wrangler.toml").read_text(encoding="utf-8")
        t = t.replace("REPLACE_WITH_D1_ID", dbid).replace("OWNER/moonlight-studio", studio)
        (sch / "wrangler.toml").write_text(t, encoding="utf-8")
    r.run(WRANGLER + ["d1", "execute", D1_NAME, "--remote", "--file=schema.sql", "-y"], cwd=str(sch), extra_env=ce, desc="схема")
    sec = {"STATUS_TOKEN": env.get("SCHEDULER_STATUS_TOKEN", ""), "GH_TOKEN": env.get("GH_DISPATCH_TOKEN", ""),
           "LOGIN_VERIFIER": login_verifier(env["STUDIO_PASSPHRASE"]) if env.get("STUDIO_PASSPHRASE") else "",
           "SESSION_SECRET": env.get("SCHEDULER_SESSION_SECRET", ""), "PULL_TOKEN": env.get("SCHEDULER_PULL_TOKEN", "")}
    for k, v in sec.items():
        r.run(WRANGLER + ["secret", "put", k], cwd=str(sch), extra_env=ce, stdin="***" if dry else v, desc="Worker сири " + k)
    rc, out = r.run(WRANGLER + ["deploy"], cwd=str(sch), extra_env=ce, desc="Worker деплой (cron */5 + PWA)")
    if dry:
        return "done", "режа тайёр (dry-run)", r.plan
    m = re.search(r"https://[\w.-]+\.workers\.dev", out)
    if rc != 0 or not m:
        return "error", "деплой: " + out[-250:], r.plan
    url = m.group(0)
    common.set_env_value(common.ROOT / ".env", "PLATFORM_URL", url)
    import urllib.request
    try:
        ok = urllib.request.urlopen(url + "/health", timeout=20).status == 200
    except Exception as e:
        return "error", "деплой бўлди, лекин /health жавоб бермади: %s" % e, r.plan
    return ("done", "платформа: " + url, r.plan) if ok else ("error", "/health 200 эмас", r.plan)


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    s, n, plan = deploy(dry)
    for p in plan:
        print(" •", p)
    print(s, "-", n)
    sys.exit(0 if s == "done" else 3 if s == "waiting_user" else 1)
