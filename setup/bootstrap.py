# -*- coding: utf-8 -*-
"""AI Office — ўрнатиш оркестратори.

  python setup/bootstrap.py run        # қолган қадамларни кетма-кет бажаради (қайта бошласа, тайёрини ўтказади)
  python setup/bootstrap.py status     # ҳар қадам ҳолати
  python setup/bootstrap.py run --only telegram
  python setup/bootstrap.py run --dry-run    # булут қадамини фақат режалаштиради
  python setup/bootstrap.py reset

Чиқиш коди: 0 — ҳаммаси тайёр, 3 — эга иши керак (waiting_user), 1 — хато.
Ҳар қадам ҳолати setup/.state.json да; қадам АВТОМАТИК ҚАЙТА ТЕКШИРИЛАДИ (check), шунинг учун ўчган/бузилган нарса қайта бажарилади."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

ROOT = common.ROOT
PY = sys.executable
HINTS = {"node": "Node.js 20+ (https://nodejs.org, LTS)", "npm": "npm (Node билан келади)", "ffmpeg": "FFmpeg (winget install Gyan.FFmpeg | brew install ffmpeg | apt install ffmpeg)",
         "ffprobe": "FFmpeg билан бирга", "git": "git (https://git-scm.com)"}


def sh(args, cwd=None, timeout=900, env=None):
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=e, shell=(os.name == "nt" and args[0] in ("npm", "npx")))
    return r.returncode, common.redact((r.stdout or "") + (r.stderr or ""))


# ---------------------------------------------------------------- қадамлар: (nom, тавсиф, run(ctx)->(status,note), check()->bool)
def s_diagnosis(ctx):
    """AUTO-DIAGNOSIS: doctor хавфсиз тузатишларни ўзи қилади; ўрнатиб бўлмайдиган дастурни аниқ буйруқ билан айтади."""
    import doctor
    rows, fixed = doctor.check(net=False, fix=True)
    bad = [r for r in rows if r["status"] == "fail"]
    if bad:                                          # етишмаган дастурлар: фақат ўқувчи розилиги билан, расмий пакет менежери орқали
        import install_deps
        items = install_deps.plan()
        cons = common.read_env_json(ROOT / "config" / "company.json").get("consents", {}) if hasattr(common, "read_env_json") else {}
        if items and cons.get("install_deps"):
            for t, st, note in install_deps.apply(items):
                fixed.append("%s: %s" % (t, st))
            rows, more = doctor.check(net=False, fix=True)
            fixed += more
            bad = [r for r in rows if r["status"] == "fail"]
        elif items:
            return "waiting_user", "етишмайди: %s. Розилик берилса автоматик ўрнатилади (python setup/onboard.py --consent-install-deps), ёки: %s" % (
                ", ".join(i["tool"] for i in items), "; ".join(" ".join(i["cmd"]) for i in items if i["cmd"]))
    warn = [r for r in rows if r["status"] == "warn"]
    if bad:
        return "error", "; ".join("%s → %s" % (r["name"], r["fix"] or r["note"]) for r in bad)
    return "done", "тизим тайёр (огоҳлантириш: %d%s)" % (len(warn), "; тузатилди: " + ", ".join(fixed) if fixed else "")


def c_diagnosis():
    return False                                    # ҳар ишга туширишда қайта текширилади


def s_onboarding(ctx):
    import onboard
    if onboard.done():
        return "done", "компания маълумоти бор: %s (қайта сўралмайди)" % onboard.load().get("company_name")
    return "waiting_user", ("БИР МАРТА: компания номи ва тавсифини эгадан олиб ёзинг: python setup/onboard.py --name \"...\" --description \"...\" "
                            "[--consent-public-repo --consent-cloudflare --consent-autostart] — розилик флагларини фақат эганинг аниқ «ҳа»си билан")


def c_onboarding():
    import onboard
    return onboard.done()


def s_preflight(ctx):
    miss = []
    if sys.version_info < (3, 10):
        miss.append("Python 3.10+")
    for t in ("node", "npm", "ffmpeg", "ffprobe", "git"):
        if not shutil.which(t):
            miss.append(HINTS[t])
    if shutil.which("node"):
        rc, out = sh(["node", "-v"])
        try:
            if int(out.strip().lstrip("v").split(".")[0]) < 20:
                miss.append("Node.js 20+ (ҳозир %s)" % out.strip())
        except Exception:
            pass
    if miss:
        return "error", "ўрнатилмаган: " + "; ".join(miss)
    opt = [t for t in ("claude", "gh") if not shutil.which(t)]
    return "done", "асосий дастурлар бор" + ("; ихтиёрий йўқ: " + ", ".join(opt) if opt else "")


def c_preflight():
    return all(shutil.which(t) for t in ("node", "npm", "ffmpeg", "ffprobe", "git"))


def s_config(ctx):
    env_p, ex = ROOT / ".env", ROOT / ".env.example"
    if not env_p.exists():
        shutil.copy(ex, env_p)
    comp = ROOT / "config" / "company.json"
    if not comp.exists():
        shutil.copy(ROOT / "config" / "company.example.json", comp)
    cf = ROOT / "cloudflare_keys.env"
    if not cf.exists():
        shutil.copy(ROOT / "cloudflare_keys.env.example", cf)
    common.ensure_real_workspace()
    if (ROOT / ".git").exists() and shutil.which("git"):                      # клон ўқувчининг ўзиники: муаллиф репосига тасодифан push қилинмасин
        rc0, url = sh(["git", "remote", "get-url", "origin"], cwd=str(ROOT))
        if rc0 == 0 and "moonlight-ai-office" in url:
            sh(["git", "remote", "rename", "origin", "upstream"], cwd=str(ROOT))
    e = common.read_env(env_p)
    gen = []
    if not e.get("STUDIO_PASSPHRASE"):
        common.set_env_value(env_p, "STUDIO_PASSPHRASE", common.gen_passphrase()); gen.append("STUDIO_PASSPHRASE")
    for k in ("SCHEDULER_STATUS_TOKEN", "SCHEDULER_PULL_TOKEN", "SCHEDULER_SESSION_SECRET"):
        if not e.get(k):
            common.set_env_value(env_p, k, common.gen_secret()); gen.append(k)
    return "done", "файллар тайёр; тасодифий сирлар яратилди: %s (қийматлар кўрсатилмайди)" % (", ".join(gen) or "аввалдан бор")


def c_config():
    e = common.read_env(ROOT / ".env")
    return (ROOT / "real" / "workspace" / "REAL_WORKSPACE.txt").exists() and (ROOT / "config" / "company.json").exists() and all(e.get(k) for k in ("STUDIO_PASSPHRASE", "SCHEDULER_PULL_TOKEN", "SCHEDULER_STATUS_TOKEN", "SCHEDULER_SESSION_SECRET"))


def s_python(ctx):
    rc, out = sh([PY, "-m", "compileall", "-q", str(ROOT / "src"), str(ROOT / "dashboard"), str(ROOT / "setup")])
    return ("done", "Python код синтаксиси тоза") if rc == 0 else ("error", out[-300:])


def c_python():
    return True


def s_node(ctx):
    for d in ("creator/remotion", "setup"):
        p = ROOT / d
        if (p / "package-lock.json").exists():
            rc, out = sh(["npm", "ci", "--no-audit", "--no-fund"], cwd=str(p))
            if rc != 0:
                return "error", "%s: npm ci: %s" % (d, out[-250:])
    # Remotion'нинг видео рендер браузерини (~130 МБ) ҲОЗИР юклаймиз: биринчи видеода тармоқ узилишидан рендер йиқилмасин
    note = ""
    for attempt in range(3):
        rc, out = sh(["npx", "remotion", "browser", "ensure"], cwd=str(ROOT / "creator" / "remotion"), timeout=900)
        if rc == 0:
            note = "; рендер браузери тайёр"
            break
    else:
        note = "; ОГОҲЛАНТИРИШ: рендер браузери юкланмади (тармоқ?) — `python setup/bootstrap.py run --only node --force` билан қайта уринилади"
    return "done", "Node боғлиқликлари (қотирилган lock'дан) ўрнатилди" + note


def c_node():
    return (ROOT / "creator" / "remotion" / "node_modules").exists() and (ROOT / "setup" / "node_modules").exists()


def s_selftest(ctx):
    rc, out = sh([PY, str(ROOT / "tests" / "run_all.py")], timeout=1800, env={"PYTHONUTF8": "1"})
    last = out.strip().splitlines()[-3:]
    return ("done", " | ".join(last)) if rc == 0 else ("error", " | ".join(last))


def c_selftest():
    return True


def _launch_login_window():
    """Хавфсиз локал кириш ойнасини алоҳида жараёнда очади (15 дақиқа очиқ туради). Бир вақтда биттадан."""
    lock = ROOT / "real" / "secrets" / ".login_started"
    if os.environ.get("MOONLIGHT_NO_LAUNCH"):
        return False
    if lock.exists() and time.time() - lock.stat().st_mtime < 900:
        return False
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(str(time.time()), encoding="utf-8")
    kw = {"creationflags": 0x00000008 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
    subprocess.Popen([sys.executable, str(ROOT / "setup" / "tg_account.py"), "login"], cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    return True


def s_telegram(ctx):
    import telegram_setup
    import tg_account
    env = common.all_env()
    if not env.get("TELEGRAM_BOT_TOKEN"):                 # нолдан: ўқувчи аккаунти орқали канал+гуруҳ+бот яратилади
        if not tg_account.has_session() or not env.get("TELEGRAM_API_ID"):
            _launch_login_window()
            return "waiting_user", ("Telegram'га хавфсиз кириш ойнаси очилган (браузерда; ёпилган бўлса: python setup/tg_account.py login). "
                                    "Киргач «бўлди» денг — канал, гуруҳ, бот ва топикларни ўзим яратаман.")
        rc = tg_account.cmd_provision()
        if rc != 0:
            return "waiting_user", "Telegram аккаунт сессияси ёки яратиш тугамади (python setup/tg_account.py login / provision)"
    s, n = telegram_setup.run(None, wait_s=ctx.get("wait", 0))
    if s == "done":
        res = telegram_setup.verify()
        bad = [x for x in res if not x[1] and x[0] != "канал"]
        if bad:
            return "error", "ҳақиқий текширув ўтмади: " + "; ".join("%s — %s" % (a, c) for a, b, c in bad)[:300]
        n += "; ҳақиқий текширув: %d/%d ўтди" % (len([x for x in res if x[1]]), len(res))
    return s, n


def c_telegram():
    e = common.all_env()
    return bool(e.get("TELEGRAM_GROUP_ID") and e.get("TELEGRAM_OWNER_USER_ID"))


def s_avatars(ctx):
    import avatars_install as av
    sys.path.insert(0, str(ROOT / "src"))
    from aico.telegram_api import Telegram
    status, note = av.install(Telegram())
    return ("manual", note) if status == "skipped" else (status, note)


def c_avatars():
    return False


def s_cloud(ctx):
    import cloud_deploy
    st, note, plan = cloud_deploy.deploy(dry=ctx.get("dry", False))
    return st, note


def c_cloud():
    return bool(common.all_env().get("PLATFORM_URL"))


def s_qr(ctx):
    e = common.all_env()
    if not e.get("PLATFORM_URL"):
        return "waiting_user", "платформа ҳали деплой қилинмаган (cloud қадами)"
    out = ROOT / "setup" / "_qr_login.html"
    rc, o = sh(["node", str(ROOT / "setup" / "qr.mjs"), e["PLATFORM_URL"], str(out)], env={"STUDIO_PASSPHRASE": e["STUDIO_PASSPHRASE"]})
    if rc != 0:
        return "error", o[-200:]
    try:
        os.startfile(str(out)) if os.name == "nt" else sh(["xdg-open" if sys.platform != "darwin" else "open", str(out)])
    except Exception:
        pass
    return "waiting_user", "QR саҳифаси очилди (setup/_qr_login.html): телефон камераси билан скан қилинг, кейин `python setup/bootstrap.py qr-done`"


def c_qr():
    return (ROOT / "setup" / ".qr_done").exists()


def s_autostart(ctx):
    if not common.read_env(ROOT / ".env"):
        return "error", ".env йўқ"
    return "manual", "Windows: powershell -ExecutionPolicy Bypass -File dashboard\\autostart_real_enable.ps1 (ЭГАСИ ўзи ишга туширади — тизим созламаси)"


def c_autostart():
    return False


def s_connectors(ctx):
    import connectors
    rows = connectors.report()
    unchecked = [r["name"] for r in rows if r["status"] == "unchecked"]
    ok = [r["name"] for r in rows if r["status"] == "connected"]
    note = "уланган: %s" % (", ".join(ok) or "йўқ")
    if unchecked:
        note += "; Claude текшириши керак: %s (setup/connectors.py --record)" % ", ".join(unchecked)
    return "done", note


def c_connectors():
    return False


def s_voice(ctx):
    sys.path.insert(0, str(ROOT / "src"))
    from aico import voice_in
    k = voice_in.available()
    return ("done", "овозли бошқарув: " + k) if k else ("manual", "ихтиёрий: `pip install faster-whisper` (бепул, локал) — шунда ботдаги овозли хабарлар матнга айланади")


def c_voice():
    return False


STEPS = [("config", ".env, конфиг, тасодифий сирлар", s_config, c_config, True),
         ("onboarding", "Бир марталик онбординг (компания маълумоти, розиликлар)", s_onboarding, c_onboarding, True),
         ("diagnosis", "Авто-диагностика (дастурлар, аккаунтлар, рухсатлар)", s_diagnosis, c_diagnosis, True),
         ("preflight", "Дастурлар (Python, Node, FFmpeg, git)", s_preflight, c_preflight, True),
         ("python", "Python код текшируви", s_python, c_python, True),
         ("node", "Node боғлиқликлари", s_node, c_node, True),
         ("selftest", "Автотестлар", s_selftest, c_selftest, False),
         ("telegram", "Telegram: канал, форум-гуруҳ, бот, топиклар", s_telegram, c_telegram, True),
         ("avatars", "Ofis rasmlari (faqat o'quvchi tasdiqlasa)", s_avatars, c_avatars, False),
         ("cloud", "Булут: GitHub + Cloudflare + веб-платформа", s_cloud, c_cloud, True),
         ("qr", "Телефонга QR билан кириш", s_qr, c_qr, True),
         ("connectors", "Коннекторлар (ҳақиқий ҳолат)", s_connectors, c_connectors, False),
         ("voice", "Овозли бошқарув (локал, бепул)", s_voice, c_voice, False),
         ("autostart", "Компьютер ёқилганда автоюргизиш", s_autostart, c_autostart, False)]


def run(only=None, force=False, dry=False, wait=0):
    st = common.State()
    ctx = {"dry": dry, "wait": wait}
    rc = 0
    for name, desc, fn, chk, always_check in STEPS:
        if only and name != only:
            continue
        cur = st.get(name)
        if not force and cur.get("status") == "done" and (not always_check or chk()):
            print("✔ %-10s (аввал бажарилган, ўтказилди) %s" % (name, desc))
            continue
        print("▶ %-10s %s ..." % (name, desc), flush=True)
        try:
            status, note = fn(ctx)
        except Exception as e:
            status, note = "error", "%s: %s" % (type(e).__name__, e)
        if dry and name == "cloud" and status == "done":
            status = "planned"                              # dry-run «тайёр» ҳисобланмайди: ҳақиқий деплой алоҳида
        st.set(name, status, note)
        common.log("%s: %s %s" % (name, status, note))
        icon = {"done": "✔", "waiting_user": "⏸", "manual": "ℹ", "error": "✖", "skipped": "↷", "planned": "📝"}.get(status, "?")
        print("  %s %s — %s" % (icon, status, common.redact(note)))
        if status in ("waiting_user", "manual"):
            import guide
            c = guide.card(name)
            if c:
                print("  ЎҚУВЧИ УЧУН ҚАДАМЛАР (Claude шуларни ўзбекча, шундай етказади):\n" + c)
        if status == "waiting_user":
            return 3
        if status == "error":
            rc = 1
            if name in ("preflight", "config", "node", "diagnosis"):      # қолганлари шунга боғлиқ
                return 1
    return rc


def status():
    st = common.State()
    for name, desc, *_ in STEPS:
        s = st.get(name)
        print("%-10s %-13s %s" % (name, s.get("status", "—"), s.get("note", "")))
    return 0


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "run":
        only = argv[argv.index("--only") + 1] if "--only" in argv else None
        wait = int(argv[argv.index("--wait") + 1]) if "--wait" in argv else 0
        return run(only, "--force" in argv, "--dry-run" in argv, wait)
    if cmd == "status":
        return status()
    if cmd == "reset":
        common.State().reset(); print("ҳолат тозаланди"); return 0
    if cmd == "qr-done":
        p = ROOT / "setup" / "_qr_login.html"
        if p.exists():
            p.unlink()
        (ROOT / "setup" / ".qr_done").write_text("ok")
        common.State().set("qr", "done", "QR скан қилинди, саҳифа ўчирилди")
        print("QR саҳифаси ўчирилди"); return 0
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
