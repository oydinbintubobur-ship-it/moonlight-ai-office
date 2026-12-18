# -*- coding: utf-8 -*-
"""Сақлаш: вазифалар, ўзгармас (ҳеш занжирли) журналлар, хатолар, тасдиқлар, чиқиш қутиси."""
import json
import shutil
import threading
from pathlib import Path

from . import core


class Store:
    MARKER = core.MARKER_FILE

    @classmethod
    def reset(cls, root):
        if not core.TEST_MODE:
            raise core.PolicyViolation("REAL режимида папкани тозалаш ТАҚИҚЛАНГАН", code="real_reset_forbidden")
        root = Path(root)
        if root.exists():
            if not (root / cls.MARKER).exists() and any(root.iterdir()):
                raise core.PolicyViolation("ТЕСТ белгиси йўқ папка тозаланмайди", code="sandbox_guard")
            shutil.rmtree(root)
        return cls(root)

    def __init__(self, root):
        self.root = Path(root)
        if (self.root / core.OTHER_MARKER_FILE).exists():
            raise core.PolicyViolation("Бу папка бошқа режимга тегишли (%s): аралаштириш рад этилди"
                                       % core.OTHER_MARKER_FILE, code="mode_mix")
        if self.root.exists() and any(self.root.iterdir()) and not (self.root / self.MARKER).exists():
            raise core.PolicyViolation("Режим белгиси (%s) йўқ папкада ишлаш рад этилди" % self.MARKER, code="sandbox_guard")
        (self.root / "tasks").mkdir(parents=True, exist_ok=True)
        (self.root / "approvals").mkdir(parents=True, exist_ok=True)
        (self.root / self.MARKER).write_text(
            ("ТЕСТ ПАПКАСИ. Ичидаги ҳамма нарса сохта. Ҳақиқий маълумот йўқ.\n" if core.TEST_MODE else
             "REAL ИШ ПАПКАСИ. Ҳақиқий бизнес ҳолати. Автоматик тозаланмайди ва ўчирилмайди.\n"), encoding="utf-8")
        self._last_hash = {}
        self._lock = threading.RLock()

    # ----------------------------------------------------------- умумий
    def _read_json(self, name, default):
        p = self.root / name
        if not p.exists():
            return default
        return json.loads(p.read_text(encoding="utf-8"))

    def _write_json(self, name, obj):
        self._atomic_write(self.root / name, json.dumps(obj, ensure_ascii=False, indent=2))

    @staticmethod
    def _atomic_write(path, text):
        tmp = Path(str(path) + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        for _ in range(20):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                import time
                time.sleep(0.05)
        path.write_text(text, encoding="utf-8")

    def next_id(self, prefix, width=4):
        with self._lock:
            counters = self._read_json("counters.json", {})
            counters[prefix] = counters.get(prefix, 0) + 1
            self._write_json("counters.json", counters)
            return "%s-%0*d" % (prefix, width, counters[prefix])

    # ----------------------------------------------------------- ўзгармас журнал
    def _tail_hash(self, path):
        if not path.exists():
            return "GENESIS"
        last = None
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    last = line
        return json.loads(last)["hash"] if last else "GENESIS"

    def _append(self, name, rec):
        with self._lock:
            return self._append_locked(name, rec)

    def _append_locked(self, name, rec):
        rec = dict(rec)
        rec.setdefault("data_class", core.DATA_CLASS)
        if rec["data_class"] != core.DATA_CLASS:
            raise core.PolicyViolation("Тест режимида фақат data_class='test' ёзилади", code="data_class")
        path = self.root / ("%s.jsonl" % name)
        prev = self._last_hash.get(name)
        if prev is None:
            prev = self._tail_hash(path)
        h = core.chash({"prev": prev, "rec": rec})
        line = dict(rec)
        line["prev_hash"] = prev
        line["hash"] = h
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        self._last_hash[name] = h
        return line

    def read_log(self, name):
        path = self.root / ("%s.jsonl" % name)
        if not path.exists():
            return []
        out = []
        with open(path, "r", encoding="utf-8") as f:
            lines = [l for l in f if l.strip()]
        for i, line in enumerate(lines):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                if i == len(lines) - 1:      # ёзилаётган (ярим) охирги қатор: ўтказиб юборилади
                    break
                raise
        return out

    def repair_logs(self):
        """Компьютер ўчиб қолганда охирги қатор ярим ёзилган бўлиши мумкин: уни алоҳида сақлаб, занжирни тиклайди."""
        fixed = []
        for path in sorted(self.root.glob("*.jsonl")):
            with self._lock:
                raw = path.read_text(encoding="utf-8").split("\n")
                lines = [l for l in raw if l.strip()]
                if not lines:
                    continue
                try:
                    json.loads(lines[-1])
                    continue
                except json.JSONDecodeError:
                    pass
                torn = lines.pop()
                with open(str(path) + ".torn", "a", encoding="utf-8") as f:
                    f.write(torn + "\n")
                path.write_text("".join(l + "\n" for l in lines), encoding="utf-8")
                self._last_hash.pop(path.stem, None)
                fixed.append(path.name)
        return fixed

    def verify_chain(self, name):
        prev = "GENESIS"
        for i, line in enumerate(self.read_log(name)):
            rec = {k: v for k, v in line.items() if k not in ("prev_hash", "hash")}
            if line["prev_hash"] != prev or line["hash"] != core.chash({"prev": prev, "rec": rec}):
                return False, i
            prev = line["hash"]
        return True, None

    # ----------------------------------------------------------- вазифалар
    def new_task(self, **fields):
        tid = self.next_id("T", 4)
        ts = core.iso()
        t = {
            "task_id": tid, "parent_task_id": None, "kind": "work", "priority": "ўрта",
            "status": "Created", "created_at": ts, "updated_at": ts, "due_at": None,
            "input": {}, "success_criteria": {}, "output": None, "assumptions": [],
            "sources": [], "confidence": None, "open_questions": [], "review_verdict": None,
            "review_notes": "", "approval_required": False, "approval_reason": None,
            "approval_state": "none", "approval_id": None, "approver": None, "decided_at": None,
            "attempts": 0, "max_attempts": 2, "idempotency_key": None, "error_ref": None,
            "block_reason": None, "depends_on": [], "outward_action": None, "reviewer": None,
            "data_class": core.DATA_CLASS,
        }
        t.update(fields)
        t["task_id"] = tid
        missing = [k for k in core.TASK_REQUIRED if k not in t]
        if missing:
            raise core.SchemaError("Вазифада майдонлар етишмайди: %s" % missing)
        if t["data_class"] != core.DATA_CLASS:
            raise core.PolicyViolation("Тест режимида фақат data_class='test'", code="data_class")
        self.save_task(t)
        self.log_event(tid, "created", t["requested_by"], status="Created", task_type=t["task_type"])
        return t

    def save_task(self, t):
        self._atomic_write(self.root / "tasks" / ("%s.json" % t["task_id"]),
                           json.dumps(t, ensure_ascii=False, indent=2))

    def get_task(self, tid):
        p = self.root / "tasks" / ("%s.json" % tid)
        return json.loads(p.read_text(encoding="utf-8"))

    def all_tasks(self):
        return [json.loads(p.read_text(encoding="utf-8"))
                for p in sorted((self.root / "tasks").glob("T-*.json"))]

    def log_event(self, task_id, event, actor, **details):
        rec = {"ts": core.iso(), "task_id": task_id, "event": event, "actor": actor}
        rec.update(details)
        return self._append("task_log", rec)

    # ----------------------------------------------------------- хабарлар ва хатолар
    def log_message(self, msg):
        return self._append("messages", msg)

    def log_error(self, category, severity, task_id, agent, description, action_taken, resolved=False):
        if category not in core.ERROR_CATEGORIES:
            raise core.SchemaError("Номаълум хато категорияси: %s" % category)
        eid = self.next_id("E", 4)
        self._append("errors", {
            "error_id": eid, "ts": core.iso(), "task_id": task_id, "agent": agent,
            "category": category, "severity": severity, "description": description,
            "action_taken": action_taken, "resolved": resolved,
        })
        return eid

    # ----------------------------------------------------------- idempotency
    def find_key(self, key):
        return self._read_json("idempotency.json", {}).get(key)

    def register_key(self, key, task_id):
        with self._lock:
            d = self._read_json("idempotency.json", {})
            d[key] = task_id
            self._write_json("idempotency.json", d)

    # ----------------------------------------------------------- тасдиқлар ва чиқиш қутиси
    def save_approval(self, ap):
        self._atomic_write(self.root / "approvals" / ("%s.json" % ap["approval_id"]),
                           json.dumps(ap, ensure_ascii=False, indent=2))

    def get_approval(self, aid):
        p = self.root / "approvals" / ("%s.json" % aid)
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def log_approval_event(self, approval_id, event, actor, **details):
        rec = {"ts": core.iso(), "approval_id": approval_id, "event": event, "actor": actor}
        rec.update(details)
        return self._append("approval_log", rec)

    def outbox(self):
        return self.read_log("outbox")
