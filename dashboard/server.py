# -*- coding: utf-8 -*-
"""Локал бошқарув панели (ТЕСТ режими).

Ишга тушириш:
    python dashboard/server.py --mode llm      # ҳақиқий Claude LLM агентлари (Claude Code обунаси орқали)
    python dashboard/server.py --mode stub     # қоидали симуляция (LLM'сиз)

Хавфсизлик:
- Фақат 127.0.0.1'да тинглайди (тармоқдан кўринмайди); Host/Origin текширилади; ёзувчи сўровлар CSRF токени билан.
- Барча матн браузерда textContent орқали кўрсатилади (LLM матни HTML сифатида бажарилмайди).
- Ҳеч нарса ташқарига юборилмайди: "чиқариш" фақат СИМУЛЯЦИЯ қилинган чиқиш қутисига ёзилади.
- Тасдиқ қарорини фақат шу панелдаги инсон бера олади (агентлар gate.decide'га кира олмайди: HUMAN_IDS).
"""
import argparse
import os
import json
import queue
import secrets
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
# Режим жараён бошида белгиланади (aico импортидан ОЛДИН): TEST ва REAL алоҳида жараёнларда ишлайди
if "--env" in sys.argv:
    os.environ["AICO_MODE"] = sys.argv[sys.argv.index("--env") + 1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from aico import core                  # noqa: E402
from aico.core import BANNER           # noqa: E402
from aico.env import build_env         # noqa: E402
from aico.real_data import validate_real_data  # noqa: E402
from aico import ready_works                    # noqa: E402

HERE = Path(__file__).resolve().parent
RELEASABLE = {"publish_ad", "send_customer_message"}   # панелдан тасдиқлаш мумкин бўлган турлар


class Conflict(Exception):
    pass


class BadRequest(Exception):
    pass


class App:
    def __init__(self, mode, workspace, llm_budget=None, data_dir=None):
        self.mode = mode
        self.data_dir = data_dir
        self.env = build_env("dashboard", mode=mode, base_dir=workspace, llm_budget=llm_budget, data_dir=data_dir)
        self.csrf = secrets.token_urlsafe(24)
        self.jobs, self.q, self.lock = [], queue.Queue(), threading.RLock()
        self.running = False
        self.recovered = []
        self.jobs = self.env.store._read_json("jobs.json", [])
        threading.Thread(target=self._worker, daemon=True).start()
        self._recover()

    # ------------------------------------------------------------------ иш навбати (бир вақтда битта)
    def _save_jobs(self):
        st = self.env.store
        with st._lock:
            st._write_json("jobs.json", self.jobs)

    def _recover(self):
        """Дастур қайта ишга тушганда: тугалланмаган ишлар хавфсиз давом эттирилади.
        Тугалланган вазифаларга тегилмайди (LLM ортиқча чақирилмайди, такрорий бажарилмайди)."""
        for job in self.jobs:
            if job["status"] in ("queued", "running"):
                job["status"], job["recovered"] = "queued", True
                self.recovered.append(job["id"])
                self.q.put(job)
        known = {j.get("parent_task_id") for j in self.jobs}
        for t in self.env.store.all_tasks():
            if t["kind"] == "container" and t["status"] in ("Planned", "In_Progress") and t["task_id"] not in known:
                job = {"id": "J-%03d" % (len(self.jobs) + 1), "text": "(қайта тикланди) " + t["title"],
                       "status": "queued", "created": core.iso(), "parent_task_id": t["task_id"], "error": None,
                       "recovered": True, "kind": "resume"}
                self.jobs.append(job)
                self.recovered.append(job["id"])
                self.q.put(job)
        self._save_jobs()

    def busy(self):
        return self.running or not self.q.empty()

    def submit(self, text):
        text = (text or "").strip()
        if not (5 <= len(text) <= 1000):
            raise BadRequest("Топшириқ 5 дан 1000 белгигача бўлиши керак")
        if self.q.qsize() >= 3:
            raise Conflict("Навбат тўла (3 та). Бироз кутинг.")
        if not core.TEST_MODE:
            self.env.kb.reload()
            self.env.vault.reload()
            r = validate_real_data(self.data_dir)
            if r["errors"] or not r["ready_marketing"]:
                raise BadRequest("REAL маълумоти тайёр эмас: " + "; ".join(r["errors"][:3] + r.get("need_for_marketing", [])[:3])
                                 + ". real/data/kb.json ни тўлдиринг (шаблон: kb.template.json).")
        job = {"id": "J-%03d" % (len(self.jobs) + 1), "text": text, "status": "queued",
               "created": core.iso(), "parent_task_id": None, "error": None}
        self.jobs.append(job)
        self._save_jobs()
        self.q.put(job)
        return job

    def retry(self, parent_id):
        """Лимит ёки инструмент сабабли тўхтаган вазифани инсон буйруғи билан қайта уриш."""
        if self.busy():
            raise Conflict("AI CEO ҳозир ишлаяпти.")
        try:
            p = self.env.store.get_task(parent_id)
        except FileNotFoundError:
            raise BadRequest("Бундай вазифа йўқ")
        if p["kind"] != "container":
            raise BadRequest("Умумий вазифа ID'си керак")
        job = {"id": "J-%03d" % (len(self.jobs) + 1), "text": "(қайта уриниш) " + p["title"], "status": "queued",
               "created": core.iso(), "parent_task_id": parent_id, "error": None, "kind": "retry"}
        self.jobs.append(job)
        self._save_jobs()
        self.q.put(job)
        return job

    def _worker(self):
        while True:
            job = self.q.get()
            self.running = True
            job["status"], job["started"] = "running", core.iso()
            self._save_jobs()
            try:
                ceo = self.env.ceo
                if job.get("kind") in ("resume", "retry") or (job.get("parent_task_id") and job.get("recovered")):
                    ceo.resume_parent(job["parent_task_id"], retry_blocked=job.get("kind") == "retry")
                else:
                    def link(pid, job=job):
                        job["parent_task_id"] = pid
                        self._save_jobs()
                    rep = ceo.request({"text": job["text"], "requested_by": core.HUMAN_ID, "on_parent": link,
                                       "resume_duplicates": True})
                    job["parent_task_id"], job["result_status"] = rep["parent_task_id"], rep["status"]
                job["status"] = "done"
            except Exception as e:
                job["status"], job["error"] = "error", "%s: %s" % (type(e).__name__, e)
                traceback.print_exc()
            finally:
                job["finished"] = core.iso()
                self._save_jobs()
                self.running = False

    # ------------------------------------------------------------------ ЯГОНА умумий ҳисобот
    def overall(self):
        """Битта умумий ҳисобот. LLM фақат ҳолат ўзгарган бўлса чақирилади; акс ҳолда кэшдан."""
        if self.busy():
            raise Conflict("AI CEO ҳозир ишлаяпти. Тугагач, ҳисобот сўранг.")
        with self.lock:
            ceo = self.env.ceo
            if hasattr(ceo, "overall_summary"):
                return ceo.overall_summary()
            facts = ceo.overall_report()
            rep = {"ts": core.iso(), "facts_hash": core.chash(facts)[:16], "facts": facts, "ceo_summary": None,
                   "llm_error": None, "summary_warning": None}
            self.env.store._write_json("overall_report.json", rep)
            return dict(rep, cached=False)

    # ------------------------------------------------------------------ ҳолат
    def state(self):
        for _ in range(4):
            try:
                return self._state()
            except (json.JSONDecodeError, PermissionError, FileNotFoundError):
                import time
                time.sleep(0.1)
        return self._state()

    def _state(self):
        st, env = self.env.store, self.env
        tasks = st.all_tasks()
        errors = st.read_log("errors")
        overall = st._read_json("overall_report.json", None)
        parents = []
        for p in sorted([t for t in tasks if t["kind"] == "container"], key=lambda t: t["task_id"], reverse=True):
            kids = [t for t in tasks if t["parent_task_id"] == p["task_id"]]
            ids = {p["task_id"]} | {k["task_id"] for k in kids}
            rep = env.ceo.report(p["task_id"])
            parents.append({
                "task_id": p["task_id"], "title": p["title"], "text": p["input"].get("text"),
                "status": p["status"], "created_at": p["created_at"], "due_at": p["due_at"],
                "kids": [{"task_id": k["task_id"], "type": k["task_type"], "title": k["title"], "owner": k["owner_agent"],
                          "reviewer": k["reviewer"], "status": k["status"], "attempts": k["attempts"],
                          "max_attempts": k["max_attempts"], "block_reason": k["block_reason"],
                          "open_questions": k["open_questions"], "review_verdict": k["review_verdict"],
                          "review_notes": k["review_notes"], "approval_id": k["approval_id"],
                          "approval_state": k["approval_state"], "confidence": k["confidence"],
                          "llm": bool((k.get("output") or {}).get("llm_call_id"))} for k in kids],
                "needs_human": rep["needs_human"], "pending_approvals": rep["pending_approvals"],
                "errors": [{"id": e["error_id"], "category": e["category"], "severity": e["severity"],
                            "text": e["description"][:240], "task_id": e["task_id"]}
                           for e in errors if e["task_id"] in ids][-6:],
            })
        approvals = []
        for f in sorted((st.root / "approvals").glob("AP-*.json"), reverse=True):
            a = json.loads(f.read_text(encoding="utf-8"))
            parent = None
            if a["task_ids"]:
                try:
                    parent = st.get_task(a["task_ids"][0])["parent_task_id"]
                except FileNotFoundError:
                    pass
            approvals.append({k: a[k] for k in ("approval_id", "action_type", "summary", "risk", "reason", "state",
                                                "created_at", "expires_at", "decided_by", "decided_at", "task_ids",
                                                "used")} | {"content": a["content"], "parent": parent,
                                                            "can_release": a["action_type"] in RELEASABLE})
        out = [{"outbox_id": o["outbox_id"], "action_type": o["action_type"], "approval_id": o["approval_id"],
                "item": o["item"], "ts": o["ts"], "sent": o.get("sent")} for o in st.outbox()][-40:]
        llm = None
        if env.llm:
            calls = st.read_log("llm_calls")
            ok = [c for c in calls if c.get("ok")]
            llm = {"calls": len(ok), "failed": len(calls) - len(ok),
                   "models": sorted({m for c in ok for m in (c.get("models_used") or [])}),
                   "seconds": round(sum(c.get("duration_s_wall") or 0 for c in ok), 1),
                   "by_agent": {a: sum(1 for c in ok if c["agent"] == a) for a in sorted({c["agent"] for c in ok})},
                   "recent": [{"call_id": c["call_id"], "agent": c["agent"], "task_id": c["task_id"],
                               "model": (c.get("models_used") or [None])[0], "s": c.get("duration_s_wall"),
                               "ok": c.get("ok"), "ts": c["ts"]} for c in calls][-8:][::-1]}
        cur_hash = core.chash(env.ceo.overall_report())[:16]
        readiness = None
        if not core.TEST_MODE:
            try:
                self.env.kb.reload()
                self.env.vault.reload()
            except Exception:
                pass
            readiness = validate_real_data(self.data_dir)
        return {"banner": BANNER, "env": core.MODE, "readiness": readiness,
                "channels_enabled": self.env.gate.enabled_channels(), "mode": self.mode, "busy": self.busy(), "jobs": self.jobs[-6:][::-1],
                "recovered": self.recovered, "overall": overall,
                "overall_stale": (overall or {}).get("facts_hash") != cur_hash and bool(parents),
                "budget": ({"max": env.llm.max_calls_per_hour, "used": env.llm.calls_last_hour()}
                           if env.llm and env.llm.max_calls_per_hour else None),
                "parents": parents, "approvals": approvals, "outbox": out[::-1], "llm": llm}

    # ------------------------------------------------------------------ тасдиқ қарори
    def decide(self, approval_id, decision):
        if self.busy():
            raise Conflict("AI CEO ҳозир ишлаяпти. Тугагач, қарор беринг.")
        if decision not in ("approve", "decline"):
            raise BadRequest("Қарор 'approve' ёки 'decline' бўлиши керак")
        with self.lock:
            gate, ceo = self.env.gate, self.env.ceo
            ap = gate.get_approval(approval_id)
            if ap is None or ap["state"] != "pending":
                raise BadRequest("Бу тасдиқ кутилмоқда ҳолатида эмас")
            if decision == "approve" and ap["action_type"] not in RELEASABLE:
                raise BadRequest("Бу турдаги тасдиқни панелдан ТАСДИҚЛАБ бўлмайди (MVP: ижроси йўқ). Фақат рад этиш мумкин.")
            gate.decide(approval_id, decision, core.HUMAN_ID, "панелдан инсон қарори")
            result = {"decision": decision, "released": None}
            if ap["action_type"] != "kb_modify":
                ceo.apply_decision(approval_id)
            if decision == "approve":
                r = ceo.execute_release(approval_id)
                result["released"] = r
            return result



APP = None
PORT = 8765
OFFICE = None   # агентлар занжири (AI CEO → Marketing → Creator)
ALT_PORTS = []   # қўшимча портлар (масалан 8791): бир хил панел, Host/Origin текшируви сақланади


class Handler(BaseHTTPRequestHandler):
    server_version = "AICOPanel/1.0"

    def log_message(self, fmt, *args):
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").lower()
        return any(host in ("127.0.0.1:%d" % p, "localhost:%d" % p) for p in [PORT] + ALT_PORTS)

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; media-src 'self'; img-src 'self'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _media(self, name):
        p = ready_works.media_path(name)
        if not p:
            return self._json(404, {"error": "топилмади"})
        size = os.path.getsize(p)
        ctype = "video/mp4" if p.lower().endswith(".mp4") else "image/png"
        a, b = 0, size - 1
        rng = self.headers.get("Range")
        code = 200
        if rng and rng.startswith("bytes="):
            try:
                x, y = rng[6:].split("-", 1)
                a = int(x) if x else 0
                b = int(y) if y else size - 1
                b = min(b, size - 1)
                code = 206
            except ValueError:
                a, b, code = 0, size - 1, 200
        n = b - a + 1
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(n))
        if code == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(a)
            left = n
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    break
                left -= len(chunk)

    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"error": "рухсат йўқ (Host)"})
        if self.path == "/" or self.path.startswith("/?"):
            html = (HERE / "index.html").read_text(encoding="utf-8")
            html = html.replace("__CSRF__", APP.csrf).replace("__MODE__", APP.mode).replace("__ENV__", core.MODE)
            return self._send(200, html, "text/html; charset=utf-8")
        if self.path == "/api/state":
            try:
                return self._json(200, APP.state())
            except Exception as e:
                traceback.print_exc()
                return self._json(500, {"error": "%s: %s" % (type(e).__name__, e)})
        if self.path == "/api/office" and not core.TEST_MODE:
            return self._json(200, OFFICE.snapshot())
        if self.path == "/api/ready" and not core.TEST_MODE:
            return self._json(200, ready_works.list_ready())
        if self.path.startswith("/media/") and not core.TEST_MODE:
            return self._media(self.path[len("/media/"):].split("?")[0])
        if self.path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        return self._json(404, {"error": "топилмади"})

    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"error": "рухсат йўқ (Host)"})
        origin = self.headers.get("Origin")
        if origin and not any(origin in ("http://127.0.0.1:%d" % p, "http://localhost:%d" % p) for p in [PORT] + ALT_PORTS):
            return self._json(403, {"error": "рухсат йўқ (Origin)"})
        if self.headers.get("X-CSRF-Token") != APP.csrf:
            return self._json(403, {"error": "CSRF токени нотўғри"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 20000:
                raise BadRequest("сўров ҳаддан катта")
            body = json.loads(self.rfile.read(n) or b"{}")
            p = self.path
            if p == "/api/tasks":
                return self._json(200, {"job": APP.submit(body.get("text"))})
            if p.startswith("/api/approvals/"):
                return self._json(200, APP.decide(p.rsplit("/", 1)[1], body.get("decision")))
            if p == "/api/studio/sync" and not core.TEST_MODE:
                return self._json(200, ready_works.studio_cycle(lambda t, ref=None: OFFICE.submit(t, source="platform", ref=ref), build_snapshot, lambda i, d: APP.decide(i, d)))
            if p == "/api/ready/sync" and not core.TEST_MODE:
                try:
                    return self._json(200, ready_works.sync_cloud())
                except ValueError as e:
                    raise BadRequest(str(e))
            if p == "/api/ready/decision" and not core.TEST_MODE:
                try:
                    return self._json(200, ready_works.decide(str(body.get("task")), body.get("version"), body.get("decision"), body.get("feedback")))
                except ValueError as e:
                    raise BadRequest(str(e))
            if p == "/api/office/tasks" and not core.TEST_MODE:
                try:
                    return self._json(200, {"task": OFFICE.submit(body.get("text"), source="telegram" if (body.get("meta") or {}).get("thread") else "panel", ref=body.get("ref"), meta=body.get("meta"))})
                except ValueError as e:
                    raise BadRequest(str(e))
            if p == "/api/office/retry" and not core.TEST_MODE:
                try:
                    return self._json(200, {"task": OFFICE.retry(str(body.get("id")))})
                except ValueError as e:
                    raise BadRequest(str(e))
            if p == "/api/report":
                return self._json(200, APP.overall())
            if p.startswith("/api/retry/"):
                return self._json(200, {"job": APP.retry(p.rsplit("/", 1)[1])})
            return self._json(404, {"error": "топилмади"})
        except BadRequest as e:
            return self._json(400, {"error": str(e)})
        except Conflict as e:
            return self._json(409, {"error": str(e)})
        except (core.AICompanyError, json.JSONDecodeError) as e:
            return self._json(400, {"error": "%s: %s" % (type(e).__name__, e)})
        except Exception as e:
            traceback.print_exc()
            return self._json(500, {"error": "%s: %s" % (type(e).__name__, e)})


def build_snapshot():
    """Веб-илова учун: агентлар, вазифалар, тасдиқлар, ҳисобот (шифрланиб булутга чиқади). Фақат ўқийди."""
    import datetime
    st = APP.state()
    rd = st.get("readiness") or {}
    llm = st.get("llm") or {}
    bg = st.get("budget") or {}
    of = OFFICE.snapshot() if OFFICE else {"agents": [], "tasks": []}
    SM = {"running": "ишлаяпти", "waiting": "кутаяпти", "error": "хатолик"}
    agents = [{"name": a["name"], "role": a["role"], "ready": a["state"] != "error", "state": SM.get(a["state"], a["state"]),
               "detail": ("вазифа " + a["task"]) if a["task"] else ("хато: " + str(a["error"])[:80] if a["error"] else ("охирги муваффақият: " + str(a["last_ok"])[:16] if a["last_ok"] else "")),
               "since": a["since"]} for a in of["agents"]]
    agents.append({"name": "Sales", "role": "Сотув ва лидлар", "ready": bool(rd.get("ready_sales")), "state": "кутаяпти" if rd.get("ready_sales") else "тайёр эмас (лид йўқ)",
                   "detail": "лидлар: %s" % ((rd.get("leads") or {}).get("jami", 0))})
    tasks = [{"id": t["id"], "text": (t["text"] or "")[:140], "status": {"queued": "навбатда", "running": "бажарилмоқда", "done": "тайёр", "error": "хатолик"}.get(t["status"], t["status"]),
              "stages": t.get("stages"), "result": (t.get("result") or t.get("error") or "")[:1200]} for t in of["tasks"][:8]]
    try:
        for ln in open(ready_works.os.path.join(ready_works.STATE_DIR, "tasks.jsonl"), encoding="utf-8").read().splitlines()[-5:][::-1]:
            t = json.loads(ln)
            if t.get("text"):
                tasks.append({"id": t["id"], "text": t["text"][:140], "status": "Telegram: " + str(t.get("status", ""))})
    except Exception:
        pass
    approvals = [{"id": a["approval_id"], "title": (a.get("summary") or a.get("action_type") or "")[:140], "detail": (a.get("reason") or "")[:140],
                  "releasable": bool(a.get("can_release"))} for a in st.get("approvals", []) if a.get("state") == "pending"][:10]
    vids = ready_works.list_ready() if hasattr(ready_works, "list_ready") else []
    ov = st.get("overall") or {}
    lines = ["Вазифалар: %d, тасдиқ кутаётган қарорлар: %d." % (len(tasks), len(approvals)),
             "Тайёр видеолар: %d." % len(vids if isinstance(vids, list) else vids.get("items", []))]
    if bg:
        lines.append("LLM лимити (соатига): %s/%s." % (bg.get("used"), bg.get("max")))
    if ov.get("summary"):
        lines.append(str(ov["summary"])[:600])
    return {"ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "agents": agents, "tasks": tasks[:14],
            "approvals": approvals, "report": "\n".join(lines)}


def main():
    global APP, PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", choices=["test", "real"], default="test", help="TEST (сохта маълумот) ёки REAL (ҳақиқий бизнес)")
    ap.add_argument("--mode", choices=["llm", "stub"], default="llm")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--data", default=str(BASE / "real" / "data"))
    ap.add_argument("--llm-budget", type=int, default=40, help="соатига максимал LLM чақирув (обунани асраш)")
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--alias-port", type=int, action="append", default=[], help="қўшимча порт (бир хил панел)")
    a = ap.parse_args()
    PORT = a.port or (8777 if core.TEST_MODE else 8778)
    if a.workspace is None:
        a.workspace = str(BASE / "runtime" / "dashboard") if core.TEST_MODE else str(BASE / "real" / "workspace")
    if core.TEST_MODE != (a.env == "test"):
        raise SystemExit("--env ва AICO_MODE мос эмас")
    Path(a.workspace).mkdir(parents=True, exist_ok=True)
    APP = App(a.mode, a.workspace, a.llm_budget, a.data if not core.TEST_MODE else None)
    global OFFICE
    if not core.TEST_MODE:
        from aico.office import Office
        try:
            from aico.office_notify import Notifier
            _nt = Notifier()
        except Exception:
            _nt = None                                # Telegram созланмаган бўлса, Office барибир ишлайди
        OFFICE = Office(legacy_submit=lambda t: APP.submit(t), notify=(_nt.on_done if _nt else None))
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    for ap_ in a.alias_port:
        if ap_ != PORT:
            ALT_PORTS.append(ap_)
            threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", ap_), Handler).serve_forever, daemon=True).start()
    if not core.TEST_MODE:
        def _studio_loop():
            import time
            time.sleep(20)
            while True:
                try:
                    ready_works.studio_cycle(lambda t, ref=None: OFFICE.submit(t, source="platform", ref=ref), build_snapshot, lambda i, d: APP.decide(i, d))
                except Exception:
                    pass
                time.sleep(180)
        threading.Thread(target=_studio_loop, daemon=True).start()
    print("%s панели: http://127.0.0.1:%d  (режим: %s, иш папкаси: %s)" % (core.MODE.upper(), PORT, a.mode, a.workspace), flush=True)
    print("Тўхтатиш: Ctrl+C. Ҳеч нарса ташқарига юборилмайди.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
