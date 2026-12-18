# -*- coding: utf-8 -*-
"""Тестлар 'бўш' эмаслигини текшириш: назоратни атайлаб бузамиз, тегишли сценарий ЙИҚИЛИШИ керак.

Ишга тушириш:  python tests/mutation_check.py
"""
import sys
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import run_scenarios as rs                     # noqa: E402
from aico import agents, bus, core, env as envmod, gate, storage, tools   # noqa: E402


def lax_check(self, aid, action, content):
    return self.store.get_approval(aid) or {}


def leaky_contact(self, lead_id, fields, purpose, approval_id=None):
    return {f: self._leads[lead_id]["contact"][f] for f in fields}


def always_accept(self, msg):
    return "review_verdict", {"verdict": "accept", "notes": "ёлғон қабул", "issues": []}


MUTANTS = [
    ("Дарвоза текширувини бўшатиш (ҳеш/ҳолат/бир марталик йўқ)", [(gate.Gate, "check", lax_check)], ["s6", "s9", "s10"]),
    ("Сейф тасдиқсиз алоқа маълумотини беради", [(gate.LeadVault, "get_contact", leaky_contact)], ["s7"]),
    ("Агент 'Accepted'/'Done' ўрната олади", [(core, "RIGHTS", dict(core.RIGHTS, worker={"In_Progress", "Submitted", "Failed", "Accepted", "Done"}))], ["s10"]),
    ("Агент→агент маршрутга рухсат", [(bus, "ROUTES", bus.ROUTES | {("worker", "worker")})], ["s10"]),
    ("Конверт текшируви ўчирилган", [(core, "validate_envelope", lambda m: [])], ["s10"]),
    ("Инструментга қайта уриниш йўқ", [(tools.ToolRegistry, "__init__", lambda self, store, max_retries=0: (setattr(self, "store", store), setattr(self, "tools", {}), setattr(self, "down", set()), setattr(self, "max_retries", 0)) and None)], ["s5"]),
    ("Idempotency ўчирилган", [(storage.Store, "find_key", lambda self, k: None)], ["s4"]),
    ("Текширувчи ҳамма нарсани қабул қилади", [(agents.MarketingHead, "handle", always_accept)], ["s11", "s12"]),
]


def run_one(fn_name, tag):
    envmod.RUN_ID = "mut_%s" % tag
    try:
        sc = getattr(rs, fn_name)()
        return sc.ok
    except Exception:
        return False   # ҳалокат ҳам 'йиқилди' деб ҳисобланади
    finally:
        core.set_clock(None)


if __name__ == "__main__":
    bad = 0
    # назорат: бузилмаган ҳолатда ҳаммаси ўтиши керак
    base_ok = all(run_one(n, "base_" + n) for n in ["s4", "s5", "s6", "s7", "s9", "s10", "s11", "s12"])
    print("Бузилмаган ҳолат: %s" % ("ҳаммаси ЎТДИ (тўғри)" if base_ok else "ЎТМАДИ (муаммо!)"))
    for i, (name, patches, scen) in enumerate(MUTANTS):
        ctxs = [mock.patch.object(obj, attr, val) for obj, attr, val in patches]
        for c in ctxs:
            c.start()
        try:
            res = {n: run_one(n, "m%d_%s" % (i, n)) for n in scen}
        finally:
            for c in reversed(ctxs):
                c.stop()
        caught = not all(res.values())
        bad += 0 if caught else 1
        print("%s  бузиш: %-62s сценарийлар: %s" % ("ТУТИЛДИ " if caught else "ЎТИБ КЕТДИ", name,
                                                     {k: ("ўтди" if v else "йиқилди") for k, v in res.items()}))
    # журналга аралашув аниқланади
    envmod.RUN_ID = "mut_chain"
    sc = rs.s1()
    e = sc.env
    p = e.sandbox / "messages.jsonl"
    txt = p.read_text(encoding="utf-8")
    p.write_text(txt.replace("task_assign", "task_assigX", 1), encoding="utf-8")
    ok, idx = e.store.verify_chain("messages")
    print("%s  журналга қўлда аралашув ҳеш занжири орқали аниқланди (қатор %s)" % ("ТУТИЛДИ " if not ok else "ЎТИБ КЕТДИ", idx))
    bad += 0 if not ok else 1
    print("Тутилмаган бузишлар: %d" % bad)
    sys.exit(1 if (bad or not base_ok) else 0)
