# -*- coding: utf-8 -*-
"""КОННЕКТОРЛАР: ҳар хизмат учун ҲАҚИҚАТАН нима қўллаб-қувватланади ва ҳозир уланганми — ҳақиқий текширув билан.

  python setup/connectors.py                # жадвал (имконият + ҳолат)
  python setup/connectors.py --json
  python setup/connectors.py --record instagram=connected:moonlight   # Claude текширган ҳолатни ёзиш (setup/.connectors.json)

Икки турдаги текширув:
  • скрипт ўзи (ҳақиқий тармоқ чақируви): GitHub, Telegram, Cloudflare;
  • Claude текширади (OAuth коннекторлар скриптга кўринмайди): Claude `session_connectors_status`, Windsor `get_connectors`,
    vidIQ `vidiq_social_account_list`, ElevenLabs `account_get_usage` ни чақириб, натижани --record билан ёзади.
Ёзилмаган ҳолат «ТЕКШИРИЛМАГАН» деб чиқади — ҳеч қачон «уланган» эмас. Сир қийматлари чиқарилмайди."""
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

ROOT = common.ROOT
REG = Path(__file__).resolve().parents[1] / "connectors" / "connectors.json"
REC = ROOT / "setup" / ".connectors.json"


def _get(url, headers=None, timeout=15):
    h = {"User-Agent": "moonlight-installer/1.0"}; h.update(headers or {})
    rq = urllib.request.Request(url, headers=h)
    return json.loads(urllib.request.urlopen(rq, timeout=timeout).read().decode("utf-8"))


def live_checks():
    """Скрипт ўзи текшира оладиганлар: {id: (ҳолат, изоҳ)}; ҳолат: connected | not_connected | error."""
    out = {}
    env = dict(common.read_env(ROOT / "cloudflare_keys.env")); env.update(common.read_env(ROOT / ".env"))
    # GitHub
    if shutil.which("gh"):
        r = subprocess.run(["gh", "api", "user", "-q", ".login"], capture_output=True, text=True, timeout=30, shell=(sys.platform == "win32"))
        if r.returncode == 0 and r.stdout.strip():
            sc = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, timeout=30, shell=(sys.platform == "win32"))
            wf = "workflow" in (sc.stdout + sc.stderr)
            out["github"] = ("connected", "логин: %s; workflow рухсати: %s" % (r.stdout.strip(), "бор" if wf else "ЙЎҚ (gh auth refresh -s workflow)"))
        else:
            out["github"] = ("not_connected", "gh auth login -s workflow")
    else:
        out["github"] = ("not_connected", "gh ўрнатилмаган")
    # Telegram
    tok = env.get("TELEGRAM_BOT_TOKEN")
    if tok:
        try:
            me = _get("https://api.telegram.org/bot%s/getMe" % tok)["result"]
            gid = env.get("TELEGRAM_GROUP_ID")
            note = "@%s" % me.get("username")
            if gid:
                ch = _get("https://api.telegram.org/bot%s/getChat?chat_id=%s" % (tok, gid))["result"]
                note += "; гуруҳ: %s, форум: %s" % (ch.get("title"), ch.get("is_forum"))
            out["telegram"] = ("connected", note)
        except Exception as e:
            out["telegram"] = ("error", common.redact(str(e))[:100])
    else:
        out["telegram"] = ("not_connected", "TELEGRAM_BOT_TOKEN бўш")
    # Cloudflare
    cf = env.get("CLOUDFLARE_API_TOKEN")
    if cf:
        try:
            r = _get("https://api.cloudflare.com/client/v4/user/tokens/verify", {"Authorization": "Bearer " + cf})
            out["cloudflare"] = ("connected" if r.get("success") else "error", "токен " + ("ишлайди" if r.get("success") else "ишламайди"))
        except Exception as e:
            out["cloudflare"] = ("error", common.redact(str(e))[:100])
    elif env.get("PLATFORM_URL"):                 # токен файлда йўқ, лекин платформа аллақачон деплой қилинган (wrangler login орқали)
        try:
            r = _get(env["PLATFORM_URL"].rstrip("/") + "/health")
            out["cloudflare"] = ("connected" if r.get("ok") else "error", "Worker /health: " + ("ок" if r.get("ok") else "хато"))
        except Exception as e:
            out["cloudflare"] = ("error", common.redact(str(e))[:100])
    else:
        out["cloudflare"] = ("not_connected", "CLOUDFLARE_API_TOKEN бўш")
    return out


def load_rec():
    try:
        return json.loads(REC.read_text(encoding="utf-8"))
    except Exception:
        return {}


def report(net=True):
    reg = json.loads(REG.read_text(encoding="utf-8"))["connectors"]
    live = live_checks() if net else {}
    rec = load_rec()
    rows = []
    for c in reg:
        i = c["id"]
        if i in live:
            st, note, src = live[i][0], live[i][1], "скрипт текширди"
        elif i in rec:
            st, note, src = rec[i]["status"], rec[i].get("note", ""), "Claude текширди (%s)" % rec[i].get("ts", "")
        else:
            st, note, src = "unchecked", "ТЕКШИРИЛМАГАН", "Claude текширади"
        rows.append({"id": i, "name": c["name"], "connect": c["connect"], "status": st, "note": note, "source": src,
                     "what": c["what"], "not": c["not"], "student_does": c["student_does"], "cost": c["cost"]})
    return rows


def record(spec):
    import time
    k, v = spec.split("=", 1)
    status, _, note = v.partition(":")
    if status not in ("connected", "not_connected", "error"):
        raise SystemExit("ҳолат: connected | not_connected | error")
    rec = load_rec()
    rec[k] = {"status": status, "note": note[:120], "ts": time.strftime("%Y-%m-%d")}
    REC.parent.mkdir(parents=True, exist_ok=True)
    REC.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    for x in a:
        if x.startswith("--record"):
            pass
    if "--record" in a:
        record(a[a.index("--record") + 1]); print("ёзилди"); return 0
    rows = report()
    if "--json" in a:
        print(json.dumps(rows, ensure_ascii=False)); return 0
    sym = {"connected": "✔", "not_connected": "⚠", "error": "✖", "unchecked": "?"}
    for r in rows:
        print("%s %-26s %-13s %s  [%s]" % (sym[r["status"]], r["name"], r["connect"], r["note"], r["source"]))
        for n in r["not"][:1]:
            print("     чеклов:", n[:150])
    print("Изоҳ: «?» — Claude текшириб --record билан ёзмагунча уланган деб ҳисобланмайди.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
