# -*- coding: utf-8 -*-
"""Хабар шинаси: формат текшируви, маршрут қоидалари, журнал. Агентлар фақат AI CEO орқали гаплашади."""
from . import core

# (юборувчи роли, қабул қилувчи роли)
ROUTES = {
    ("ceo", "worker"), ("ceo", "reviewer"), ("ceo", "human"),
    ("worker", "ceo"), ("reviewer", "ceo"), ("human", "ceo"),
}


class Bus:
    def __init__(self, store):
        self.store = store
        self.handlers = {}

    def register(self, name, fn):
        self.handlers[name] = fn

    def new_message(self, mtype, frm, to, task_id, correlation_id, payload):
        return {
            "message_id": self.store.next_id("M", 6), "type": mtype, "from": frm, "to": to,
            "task_id": task_id, "correlation_id": correlation_id, "timestamp": core.iso(),
            "data_class": core.DATA_CLASS, "schema_version": core.SCHEMA_VERSION, "payload": payload,
        }

    def send(self, msg):
        errs = core.validate_envelope(msg)
        if errs:
            self.store.log_error("bad_input", "ўрта", msg.get("task_id") if isinstance(msg, dict) else None,
                                 msg.get("from") if isinstance(msg, dict) else None,
                                 "Хабар формати нотўғри: " + "; ".join(errs), "хабар қабул қилинмади")
            raise core.SchemaError("; ".join(errs))
        rf = core.ROLE_OF.get(msg["from"])
        rt = core.ROLE_OF.get(msg["to"])
        if (rf, rt) not in ROUTES:
            self.store.log_error("policy_violation", "юқори", msg["task_id"], msg["from"],
                                 "Рухсатсиз маршрут: %s → %s" % (msg["from"], msg["to"]),
                                 "хабар қабул қилинмади")
            raise core.PolicyViolation("Рухсатсиз маршрут: %s → %s" % (msg["from"], msg["to"]), code="route")
        self.store.log_message(msg)
        handler = self.handlers.get(msg["to"])
        if handler is None:
            return None
        try:
            rtype, rpayload = handler(msg)
        except Exception as e:  # агент ичидаги ҳар қандай ҳалокат
            rtype, rpayload = "error_report", {
                "category": "agent_failure", "description": "%s: %s" % (type(e).__name__, e)}
        resp = self.new_message(rtype, msg["to"], msg["from"], msg["task_id"], msg["correlation_id"], rpayload)
        errs = core.validate_envelope(resp)
        if errs:
            self.store.log_error("bad_input", "ўрта", msg["task_id"], msg["to"],
                                 "Агент жавоби формати нотўғри: " + "; ".join(errs), "жавоб хато деб қабул қилинди")
            resp = self.new_message("error_report", msg["to"], msg["from"], msg["task_id"],
                                    msg["correlation_id"],
                                    {"category": "agent_failure",
                                     "description": "Жавоб формати нотўғри: " + "; ".join(errs)})
        self.store.log_message(resp)
        return resp
