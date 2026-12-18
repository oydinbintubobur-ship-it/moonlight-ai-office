# -*- coding: utf-8 -*-
"""AI IT ва AI QA — ҳақиқий (LLM'сиз, детерминистик) ижрочилар.

IT: `setup/doctor.py` орқали тизим диагностикаси (дастурлар, аккаунтлар, рухсатлар, сирларнинг БОР/ЙЎҚлиги) + Office ҳолати.
QA: тезкор автотестлар (агентлар занжири, ўрнатиш/махфийлик) — натижа сони билан.
Иккови ҳам ТАШҚАРИГА ҳеч нарса юбормайди ва сир қийматларини чиқармайди."""
import json
import os
import subprocess
import sys

from .telegram_api import ROOT


def _run(args, timeout):
    env = dict(os.environ, PYTHONUTF8="1")
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env)


def it_report(net=True):
    try:
        r = _run([sys.executable, os.path.join(ROOT, "setup", "doctor.py"), "--json"] + (["--net"] if net else []), 120)
        d = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception as e:
        return "❌ AI IT: диагностика ишламади: %s" % str(e)[:200]
    bad = [x for x in d["rows"] if x["status"] == "fail"]
    warn = [x for x in d["rows"] if x["status"] == "warn"]
    out = ["🛠 AI IT ҳисоботи", "Хато: %d · огоҳлантириш: %d · текширув: %d" % (len(bad), len(warn), len(d["rows"]))]
    for x in bad:
        out.append("✖ %s — %s %s" % (x["name"], x["note"], ("→ " + x["fix"]) if x["fix"] else ""))
    for x in warn[:8]:
        out.append("⚠ %s — %s %s" % (x["name"], x["note"], ("→ " + x["fix"]) if x["fix"] else ""))
    out.append("Ҳаммаси соз." if not bad and not warn else ("Хавфсиз тузатиш: python setup/doctor.py --fix" if any("--fix" in x["fix"] for x in warn) else ""))
    return "\n".join(o for o in out if o)


def qa_report():
    res, ok_all = [], True
    for t in ("tests/test_office.py", "tests/test_setup.py"):
        try:
            r = _run([sys.executable, os.path.join(ROOT, t)], 300)
            tail = (r.stderr or r.stdout).strip().splitlines()
            ran = next((l for l in tail if l.startswith("Ran ")), "?")
            ok = r.returncode == 0
        except Exception as e:
            ran, ok = "хато: %s" % str(e)[:80], False
        ok_all = ok_all and ok
        res.append("%s %s — %s" % ("✔" if ok else "✖", os.path.basename(t), ran))
    return "\n".join(["🧪 AI QA ҳисоботи (тезкор тўплам)"] + res + ["Натижа: " + ("ҲАММАСИ ЎТДИ" if ok_all else "ХАТО БОР — `python tests/run_all.py` билан батафсил кўринг"),
                                                                     "Тўлиқ тўплам (6 та): python tests/run_all.py"])
