# -*- coding: utf-8 -*-
"""«Тайёр ишлар» бўлими (Moonlight AI платформаси) учун умумий мантиқ.

Видеолар Telegram'га ЭМАС, платформага келади. Қарорлар (Маъқул / Қайта ишла / Рад) шу ерда ёзилади.
ХАВФСИЗЛИК: бу модул ҳеч қаерга жойламайди ва хабар юбормайди. «Маъқул» фақат тасдиқни қайд этади.
"""
import json
import os
import threading
import time

from .telegram_api import ROOT

STATE_DIR = os.path.join(ROOT, "real", "workspace", "telegram")
STATE = os.path.join(STATE_DIR, "state.json")
OUT_DIR = os.path.join(ROOT, "real", "content", "out")
_lock = threading.Lock()
_job = {"running": None, "error": None}


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _read():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {}


def _save_video(tid, rec):
    """Бот билан тўқнашмаслик учун: фақат 'videos' калитини ёзади."""
    d = _read()
    d.setdefault("videos", {})[tid] = rec
    tmp = STATE + ".tmp%d" % os.getpid()
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


def _append(name, obj):
    with open(os.path.join(STATE_DIR, name), "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def list_ready():
    vids = _read().get("videos", {})
    out = []
    for tid, v in sorted(vids.items(), reverse=True):
        p = v.get("path") or ""
        if not p or not os.path.exists(p) or v.get("status") == "archived":
            continue
        plan = v.get("plan") or {}
        out.append({"task": tid, "version": v.get("version"), "file": os.path.basename(p), "topic": v.get("topic"),
                    "status": v.get("status") or "ready", "hook": plan.get("hook"), "caption": plan.get("caption"),
                    "hashtags": plan.get("hashtags") or [], "points": plan.get("points") or [], "cta": plan.get("cta"),
                    "probe": v.get("probe"), "media_id": v.get("media_id"), "feedback": v.get("feedback")})
    return {"items": out, "working": _job["running"], "error": _job["error"]}


def media_path(name):
    """Фақат out/ папкасидаги .mp4 ва .png файлларга рухсат (папкадан чиқиш йўқ)."""
    if not name or "/" in name or "\\" in name or ".." in name or not name.lower().endswith((".mp4", ".png")):
        return None
    p = os.path.join(OUT_DIR, name)
    return p if os.path.isfile(p) else None


def decide(tid, version, decision, feedback=None):
    """decision: approve | rework | reject. Ҳеч қачон жойламайди."""
    with _lock:
        v = _read().get("videos", {}).get(tid)
        if not v or str(v.get("version")) != str(version):
            raise ValueError("бу эски версия ёки топилмади")
        if v.get("status") in ("published",):
            raise ValueError("бу видео аллақачон жойланган")
        _append("decisions.jsonl", {"ts": _now(), "decision": "platform:%s:%s:%s" % (decision, tid, version)})
        if decision == "approve":
            v["status"] = "approved_for_instagram"
            _save_video(tid, v)
            _append("approved_queue.jsonl", {"ts": _now(), "task": tid, "version": v["version"], "path": v["path"],
                                              "caption": v["plan"]["caption"], "hashtags": v["plan"]["hashtags"],
                                              "posted": False, "via": "platform"})
            return {"status": v["status"], "note": "Маъқул қайд этилди. ҲАЛИ ЖОЙЛАНМАДИ: Instagram'га жойлашни Claude сеансида сиз билан бирга бажарамиз."}
        if decision == "reject":
            v["status"] = "rejected"
            _save_video(tid, v)
            return {"status": "rejected", "note": "Рад этилди. Жойланмайди."}
        if decision == "rework":
            fb = (feedback or "").strip()
            if len(fb) < 3:
                raise ValueError("нимани ўзгартириш кераклигини ёзинг")
            if _job["running"]:
                raise ValueError("Creator ҳозир бошқа видео устида ишлаяпти")
            v["status"] = "reworking"
            v["feedback"] = fb[:600]
            _save_video(tid, v)
            _job["running"], _job["error"] = tid, None
            threading.Thread(target=_rework, args=(tid, fb[:600]), daemon=True).start()
            return {"status": "reworking", "note": "Creator янги версия тайёрламоқда (2-4 дақиқа)."}
        raise ValueError("нотўғри қарор")


def _rework(tid, feedback):
    try:
        from . import telegram_bot as tb
        v = _read()["videos"][tid]
        plan = tb.plan_video(v["topic"], feedback, v.get("plan"))
        ver = int(v["version"]) + 1
        out = os.path.join(OUT_DIR, "auto_%s_v%d.mp4" % (tid, ver))
        tb.render_video(plan, out)
        v.update(version=ver, plan=plan, path=out, probe=tb.probe_video(out), status="ready", feedback=None)
        _save_video(tid, v)
        _append("tasks.jsonl", {"id": tid, "version": ver, "ts": _now(), "kind": "video_made", "via": "platform"})
    except Exception as e:
        _job["error"] = "%s: %s" % (tid, str(e)[:160])
        v = _read().get("videos", {}).get(tid)
        if v:
            v["status"] = "ready"
            _save_video(tid, v)
    finally:
        _job["running"] = None


from .brand import CLOUD_REPO


def sync_cloud():
    """Булутда (GitHub Actions) рендер қилинган видеоларни платформага олиб келади. Фақат ўқийди ва юклаб олади; жойламайди."""
    import shutil, subprocess, tempfile, glob
    def gh(*a):
        r = subprocess.run(["gh", *a], capture_output=True, text=True, encoding="utf-8", timeout=180)
        if r.returncode:
            raise ValueError("gh хато: " + (r.stderr or "")[-160:])
        return r.stdout
    runs = json.loads(gh("run", "list", "-R", CLOUD_REPO, "--workflow", "render.yml", "--status", "success", "--limit", "10", "--json", "databaseId"))
    have = {str(v.get("cloud_run")) for v in _read().get("videos", {}).values()}
    added = []
    for r in runs:
        rid = str(r["databaseId"])
        if rid in have:
            continue
        tmp = tempfile.mkdtemp(prefix="cloud_")
        try:
            try:
                gh("run", "download", rid, "-R", CLOUD_REPO, "-D", tmp)
            except ValueError:
                continue                                  # артефакт муддати ўтган бўлиши мумкин
            vf = glob.glob(os.path.join(tmp, "*", "video.mp4"))
            pf = glob.glob(os.path.join(tmp, "*", "plan.json"))
            if not vf or not pf:
                continue
            plan = json.load(open(pf[0], encoding="utf-8"))
            stem = os.path.basename(os.path.dirname(vf[0]))[len("ready-"):] or rid
            tid = "%s-bulut" % stem
            dst = os.path.join(OUT_DIR, "cloud_%s_%s.mp4" % (stem, rid))
            shutil.copyfile(vf[0], dst)
            from . import telegram_bot as tb
            _save_video(tid, {"topic": plan.get("hook"), "version": 1, "plan": plan, "path": dst, "probe": tb.probe_video(dst),
                              "status": "ready", "source": "cloud", "cloud_run": rid})
            _append("tasks.jsonl", {"id": tid, "ts": _now(), "kind": "video_made", "via": "cloud", "run": rid})
            added.append(tid)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return {"added": added}


# ====================================================================== Moonlight AI Studio (PWA, интернетда)
from .brand import STUDIO_REPO
STUDIO_DIR = os.path.join(ROOT, "studio_repo")          # ҳосил қилинган нусха (калитсиз; шифрланган маълумот)
CMD_STATE = os.path.join(STATE_DIR, "studio_cmds.json")
_slock = threading.Lock()


def _run(args, cwd=None, env=None, timeout=300):
    import subprocess
    r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if r.returncode:
        raise ValueError("%s хато: %s" % (args[0], (r.stderr or r.stdout or "")[-200:]))
    return r.stdout


def _studio_env():
    from .telegram_api import load_env
    pw = load_env().get("STUDIO_PASSPHRASE") or ""
    if len(pw) < 12:
        raise ValueError(".env да STUDIO_PASSPHRASE йўқ")
    return dict(os.environ, STUDIO_PASSPHRASE=pw)


def _studio_repo():
    if not os.path.isdir(os.path.join(STUDIO_DIR, ".git")):
        _run(["git", "clone", "-q", "https://github.com/%s.git" % STUDIO_REPO, STUDIO_DIR])
    _run(["git", "pull", "--rebase", "-q", "origin", "main"], cwd=STUDIO_DIR)


def publish_studio():
    """Тайёр ишлар ҳолатини (шифрланган) интернетдаги PWA'га чиқаради. Калит .env дан, чиқишда кўринмайди."""
    with _slock:
        env = _studio_env()
        _studio_repo()
        vids = _read().get("videos", {})
        changed = []
        for tid, v in sorted(vids.items()):
            if v.get("status") in (None, "archived") or not os.path.exists(v.get("path") or ""):
                continue
            st = {"ready": "ready", "approved_for_instagram": "approved_for_instagram", "published": "published",
                  "rejected": "rejected", "reworking": "reworking"}.get(v.get("status"), "ready")
            sig = "%s:%s" % (v.get("version"), st)
            if v.get("studio_sig") == sig:
                continue
            if v.get("studio_ver") != v.get("version"):
                pf = os.path.join(STATE_DIR, "_plan_tmp.json")
                json.dump(v["plan"], open(pf, "w", encoding="utf-8"), ensure_ascii=False)
                _run(["node", "tools/ingest.mjs", "add", tid, str(v["version"]), pf, v["path"], st], cwd=STUDIO_DIR, env=env)
                os.remove(pf)
            else:
                _run(["node", "tools/ingest.mjs", "status", tid, st], cwd=STUDIO_DIR, env=env)
            v["studio_ver"], v["studio_sig"] = v.get("version"), sig
            _save_video(tid, v)
            changed.append(tid)
        if changed:
            _run(["git", "add", "-A", "data"], cwd=STUDIO_DIR)
            _run(["git", "-c", "user.name=Moonlight AI", "-c", "user.email=noreply@users.noreply.github.com", "commit", "-q", "-m", "Тайёр ишлар янгиланди"], cwd=STUDIO_DIR)
            _run(["git", "pull", "--rebase", "-q", "origin", "main"], cwd=STUDIO_DIR)
            _run(["git", "push", "-q", "origin", "main"], cwd=STUDIO_DIR)
        return {"published": changed}


def pull_commands(submit_fn=None):
    """Телефондан келган шифрланган буйруқларни (GitHub Issues) олади. Фақат тўғри махфий сўз билан шифрланганлари қабул қилинади."""
    import base64, tempfile
    with _slock:
        env = _studio_env()
        _studio_repo()
        issues = json.loads(_run(["gh", "issue", "list", "-R", STUDIO_REPO, "--state", "open", "--limit", "20", "--json", "number,body,title"]))
        done = []
        for it in sorted(issues, key=lambda x: x["number"]):
            n = it["number"]
            res = "рад этилди (махфий сўз билан шифрланмаган)"
            try:
                raw = base64.b64decode((it["body"] or "").strip(), validate=False)
                with tempfile.TemporaryDirectory() as td:
                    a, b = os.path.join(td, "a"), os.path.join(td, "b")
                    open(a, "wb").write(raw)
                    _run(["node", "tools/enc.mjs", "dec", a, b], cwd=STUDIO_DIR, env=env)
                    cmd = json.loads(open(b, encoding="utf-8").read())
                if cmd.get("type") == "decision":
                    r = decide(str(cmd["task"]), cmd["version"], cmd["decision"], cmd.get("feedback"))
                    res = "қарор қабул қилинди: %s" % r["status"]
                elif cmd.get("type") == "task" and submit_fn and len(str(cmd.get("text", ""))) >= 5:
                    submit_fn(str(cmd["text"])[:2000])
                    res = "топшириқ AI CEO'га берилди"
                else:
                    res = "тури номаълум ёки бажариб бўлмади"
            except Exception as e:
                res = "ўқилмади: %s" % str(e)[:80]
            _append("decisions.jsonl", {"ts": _now(), "decision": "studio_cmd:%d:%s" % (n, res[:40])})
            try:
                _run(["gh", "issue", "comment", str(n), "-R", STUDIO_REPO, "-b", "Буйруқ " + res])
                _run(["gh", "issue", "close", str(n), "-R", STUDIO_REPO])
            except ValueError:
                pass
            done.append({"n": n, "result": res})
        return {"commands": done}


# ---------------------------------------------------------------- Cloudflare платформаси (веб-илова) билан алоқа
def _platform():
    from .telegram_api import load_env
    e = load_env()
    url, tok = (e.get("PLATFORM_URL") or "").rstrip("/"), e.get("SCHEDULER_PULL_TOKEN") or ""
    if not url.startswith("https://") or len(tok) < 16:
        raise ValueError(".env да PLATFORM_URL/SCHEDULER_PULL_TOKEN йўқ")
    return url, tok


def _curl(method, path, body=None):
    """Worker'га сўров. Токен командали қаторда эмас, curl'нинг stdin конфигида (жараёнлар рўйхатида кўринмайди)."""
    import subprocess, tempfile
    url, tok = _platform()
    args = ["curl", "-s", "-m", "25", "-X", method, url + path, "-K", "-", "-H", "content-type: application/json", "-w", "\n%{http_code}"]
    tf = None
    if body is not None:
        tf = tempfile.NamedTemporaryFile("w", delete=False, suffix=".json", encoding="utf-8")
        tf.write(json.dumps(body, ensure_ascii=False)); tf.close()
        args += ["--data-binary", "@" + tf.name]
    try:
        r = subprocess.run(args, input='header = "Authorization: Bearer %s"\n' % tok, capture_output=True, text=True, encoding="utf-8", timeout=40)
    finally:
        if tf:
            os.remove(tf.name)
    out, _, code = (r.stdout or "").rpartition("\n")
    if code != "200":
        raise ValueError("платформа жавоби %s" % code)
    return json.loads(out or "{}")


def _cmd_seen(cid):
    f = os.path.join(STATE_DIR, "decisions.jsonl")
    if not os.path.exists(f):
        return False
    key = "platform_cmd:%s:" % cid
    return any(key in ln for ln in open(f, encoding="utf-8", errors="ignore"))


def pull_platform(submit_fn=None, approve_fn=None):
    """Веб-иловадан (Cloudflare навбати) келган шифрланган буйруқларни олади. Бир буйруқ икки марта бажарилмайди (ID бўйича)."""
    import tempfile, base64
    with _slock:
        env = _studio_env()
        _studio_repo()
        got = _curl("GET", "/api/pull").get("cmds", [])
        acked, done = [], []
        for c in got:
            cid = str(c.get("id"))
            if _cmd_seen(cid):
                acked.append(cid); continue
            res = "ўқилмади"
            try:
                raw = base64.b64decode(c["body"].strip(), validate=False)
                with tempfile.TemporaryDirectory() as td:
                    a, b = os.path.join(td, "a"), os.path.join(td, "b")
                    open(a, "wb").write(raw)
                    _run(["node", "tools/enc.mjs", "dec", a, b], cwd=STUDIO_DIR, env=env)
                    cmd = json.loads(open(b, encoding="utf-8").read())
                t = cmd.get("type")
                if t == "decision":
                    res = "қарор: %s" % decide(str(cmd["task"]), cmd["version"], cmd["decision"], cmd.get("feedback"))["status"]
                elif t == "task" and submit_fn and len(str(cmd.get("text", ""))) >= 5:
                    submit_fn(str(cmd["text"])[:2000], ref="pc:" + cid); res = "топшириқ AI CEO'га берилди"
                elif t == "approval" and approve_fn:
                    d = {"approve": "approve", "reject": "decline"}.get(cmd.get("decision"))
                    res = "тасдиқ: %s" % (approve_fn(str(cmd["approval"]), d) and d) if d else "қарор номаълум"
                else:
                    res = "тури номаълум"
            except Exception as e:
                res = "бажариб бўлмади: %s" % str(e)[:80]
            _append("decisions.jsonl", {"ts": _now(), "decision": "platform_cmd:%s:%s" % (cid, res[:40])})
            acked.append(cid); done.append({"id": cid[:6], "result": res})
        if acked:
            _curl("POST", "/api/ack", {"ids": acked, "note": "компьютер олди"})
        return {"platform_cmds": done}


def publish_snapshot(snap):
    """Агентлар/вазифалар/ҳисобот ҳолатини ШИФРЛАБ булутга қўяди (веб-илова ўқийди). Ўзгармаса — ҳар 10 дақиқада ҳаёт белгиси."""
    import hashlib, tempfile
    with _slock:
        env = _studio_env()
        _studio_repo()
        core = {k: v for k, v in snap.items() if k != "ts"}
        h = hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        pf = os.path.join(STATE_DIR, "platform.json")
        try:
            last = json.load(open(pf, encoding="utf-8"))
        except Exception:
            last = {}
        if last.get("hash") == h and time.time() - last.get("t", 0) < 600:
            return {"snapshot": "ўзгармаган"}
        with tempfile.TemporaryDirectory() as td:
            a, b = os.path.join(td, "a"), os.path.join(STUDIO_DIR, "data", "snap.enc")
            open(a, "w", encoding="utf-8").write(json.dumps(snap, ensure_ascii=False))
            _run(["node", "tools/enc.mjs", "enc", a, b], cwd=STUDIO_DIR, env=env)
        _run(["git", "add", "-A", "data/snap.enc"], cwd=STUDIO_DIR)
        _run(["git", "-c", "user.name=Moonlight AI", "-c", "user.email=noreply@users.noreply.github.com", "commit", "-q", "-m", "Ҳолат янгиланди"], cwd=STUDIO_DIR)
        _run(["git", "pull", "--rebase", "-q", "origin", "main"], cwd=STUDIO_DIR)
        _run(["git", "push", "-q", "origin", "main"], cwd=STUDIO_DIR)
        json.dump({"hash": h, "t": time.time()}, open(pf, "w", encoding="utf-8"))
        return {"snapshot": "юборилди"}


def studio_cycle(submit_fn=None, snap_fn=None, approve_fn=None):
    out = {}
    try:
        out.update(pull_commands(submit_fn))
    except ValueError as e:
        out["cmd_error"] = str(e)[:160]
    try:
        out.update(pull_platform(submit_fn, approve_fn))
    except ValueError as e:
        out["platform_error"] = str(e)[:160]
    try:
        out.update(publish_studio())
    except ValueError as e:
        out["pub_error"] = str(e)[:160]
    if snap_fn:
        try:
            out.update(publish_snapshot(snap_fn()))
        except Exception as e:
            out["snap_error"] = str(e)[:160]
    return out


def plan_tomorrow(topic, account="sim_test", hour_utc=5, days_ahead=1):
    """ЛОКАЛ AI босқичи (Claude обунаси, пулсиз): эртанги кун учун сценарий+изоҳ+ҳештег ёзади ва ШИФРЛАНГАН режани булут навбатига қўяди.
    Видеони булут рендер қилади, жойлашни булут worker'и (AI'сиз) бажаради. Режа ТАСДИҚСИЗ (approved=false) келади."""
    import datetime, tempfile
    from . import telegram_bot as tb
    env = _studio_env()
    with _slock:
        _studio_repo()
        tz = datetime.timezone(datetime.timedelta(hours=5))          # Тошкент: «эртага» шу вақт бўйича
        local_tomorrow = (datetime.datetime.now(tz) + datetime.timedelta(days=days_ahead)).date()
        day = datetime.datetime(local_tomorrow.year, local_tomorrow.month, local_tomorrow.day, hour_utc, 0, 0, tzinfo=datetime.timezone.utc)
        due = day.strftime("%Y-%m-%dT%H:%M:%SZ")
        key = "%s|%s|1" % (account, day.strftime("%Y-%m-%d"))
        vid = "DAY-%s-%s" % (day.strftime("%Y%m%d"), account)
        plan = tb.plan_video(topic)
        plan["_schedule"] = {"key": key, "account": account, "due": due, "approved": False}
        with tempfile.TemporaryDirectory() as td:
            a = os.path.join(td, "p.json")
            json.dump(plan, open(a, "w", encoding="utf-8"), ensure_ascii=False)
            os.makedirs(os.path.join(STUDIO_DIR, "queue"), exist_ok=True)
            _run(["node", "tools/enc.mjs", "enc", a, "queue/%s.enc" % vid], cwd=STUDIO_DIR, env=env)
        _run(["git", "add", "-A", "queue"], cwd=STUDIO_DIR)
        _run(["git", "-c", "user.name=Moonlight AI", "-c", "user.email=noreply@users.noreply.github.com", "commit", "-q", "-m", "Эртанги кун режаси навбатга: " + vid], cwd=STUDIO_DIR)
        _run(["git", "pull", "--rebase", "-q", "origin", "main"], cwd=STUDIO_DIR)
        _run(["git", "push", "-q", "origin", "main"], cwd=STUDIO_DIR)
        return {"video_id": vid, "key": key, "due": due, "hook": plan["hook"]}
