# -*- coding: utf-8 -*-
"""TEST/REAL ажратиш ва REAL хавфсизлик тестлари.

Ҳақиқий Claude ЧАҚИРИЛМАЙДИ (сохта CLI). REAL маълумот ўрнига вақтинчалик папкада СИНТЕТИК фикстура ишлатилади
(у real/data га ҳеч қачон нусхаланмайди). Ишга тушириш:  python tests/real_mode_check.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parents[1]
RESULTS = []


def check(name, ok, ev=""):
    RESULTS.append((name, bool(ok), ev))
    print("  %s %s%s" % ("✓" if ok else "✗", name, "" if ok else "   → " + str(ev)[:300]), flush=True)


# ====================================================================== REAL жараёни (AICO_MODE=real)
def worker(tmp):
    sys.path.insert(0, str(BASE / "src"))
    os.environ["AICO_CLAUDE_BIN"] = sys.executable
    from unittest import mock
    from aico import core, env as envmod, llm as llmmod
    from aico.real_data import validate_real_data, ensure_real_data
    from aico.storage import Store

    tmp = Path(tmp)
    prompts = []

    def fake_cli(cmd, input=None, **kw):
        system = cmd[cmd.index("--system-prompt") + 1]
        prompts.append(system + "\n" + input)
        if "Аниқ 3 та пост ёз" in input:
            res = {"posts": [{"post_id": "P%d" % i, "channel": "Instagram", "day": i,
                              "text": "Бизнесингизни режалаштиришни бошланг: намуна курс бошловчилар учун. Қадам %d." % i}
                             for i in (1, 2, 3)]}
        elif "follow-up хабар" in input:
            ids = sorted(set(re.findall(r"LEAD-\d+", input)))
            res = {"messages": [{"lead_id": i, "text": "Салом, {ИСМ}! Курс ҳақида қисқа суҳбатлашсак бўладими?"} for i in ids]}
        elif "Қуйидаги қораламани" in input:
            res = {"verdict": "accept", "issues": [], "notes": "тўғри"}
        else:
            res = {"x": 1}
        out = {"result": json.dumps(res, ensure_ascii=False) if not "БИТТА қисқа" in system else "Умумий ҳисобот: ишлар тайёр, қарор кутилмоқда.",
               "session_id": "fake-%d" % len(prompts), "modelUsage": {"claude-fake": {}},
               "usage": {"input_tokens": 1, "output_tokens": 1}, "apiKeySource": "None", "duration_ms": 1,
               "total_cost_usd": 0, "num_turns": 1, "is_error": False}
        return SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")

    def fixture(name, kb_entries, leads):
        d = tmp / name
        ensure_real_data(d, BASE / "policy" / "policy.json")
        (d / "kb.json").write_text(json.dumps({"entries": kb_entries}, ensure_ascii=False), encoding="utf-8")
        (d / "leads.json").write_text(json.dumps({"leads": leads}, ensure_ascii=False), encoding="utf-8")
        return d

    def ent(kid, sec, title, data, status="approved", dc="real"):
        return {"kb_id": kid, "section": sec, "title": title, "content": "синтетик фикстура", "data": data,
                "status": status, "owner": "OWNER", "source": "фикстура", "version": 1,
                "valid_until": "2099-12-31", "data_class": dc}
    KB = [ent("KB-BRAND-VOICE", "brand", "Бренд овози", {"tone": "аниқ", "language": "ўзбек (кирилл)", "address": "сиз"}),
          ent("KB-FORBIDDEN-PROMISES", "rules", "Тақиқлар", {"phrases": ["кафолатланган даромад"]}),
          ent("KB-COURSE-1", "course", "Намуна Академия Курси", {"description": "синтетик тавсиф", "duration": "6 ҳафта",
                                                                 "audience": "бошловчилар"})]
    LEADS = [{"lead_id": "LEAD-00%d" % i, "source": "Instagram", "interest_level": i % 4 + 1, "budget_ok": i % 2 == 0,
              "ready_in_days": 7 * i, "notes": "қўнғироқ қилинг +998 90 123 45 67 ёки a%d@mail.uz" % i,
              "contact": {"name": "Синтетик Исм %d" % i, "phone": "+998 90 123 45 6%d" % i, "email": "a%d@mail.uz" % i},
              "data_class": "real"} for i in range(1, 7)]

    TEXT = "Намуна Академия Курси учун 14 кун ичида 10 та ариза йиғиш режаси"
    print("REAL-1. Режим константалари ва папка ажратиш")
    check("Режим 'real', DATA_CLASS='real', тасдиқловчи 'OWNER' (TEST-HUMAN эмас)",
          core.MODE == "real" and core.DATA_CLASS == "real" and core.HUMAN_IDS == {"OWNER"}, (core.MODE, core.HUMAN_IDS))
    check("REAL матнда ТЕСТ белгиси йўқ (BANNER бўш), каналлар сохта эмас",
          core.BANNER == "" and "TEST" not in core.CH_IG + core.CH_TG)
    pol = json.loads((BASE / "policy" / "policy.json").read_text(encoding="utf-8"))
    check("Сиёсатда барча ташқи каналлар ўчирилган", pol["external_channels"] and not any(pol["external_channels"].values()),
          pol["external_channels"])
    try:
        envmod.build_env("x", mode="stub", base_dir=tmp / "ws0", data_dir=tmp / "d0")
        check("REAL'да симуляция (stub) режими рад этилди", False)
    except core.PolicyViolation as e:
        check("REAL'да симуляция (stub) режими рад этилди", e.code == "real_requires_llm")
    tdir = tmp / "test_like"
    tdir.mkdir()
    (tdir / "TEST_SANDBOX.txt").write_text("x")
    try:
        Store(tdir)
        check("REAL жараёни TEST папкасини очмайди", False)
    except core.PolicyViolation as e:
        check("REAL жараёни TEST папкасини очмайди", e.code == "mode_mix")
    ws_probe = tmp / "ws_probe"
    s0 = Store(ws_probe)
    (s0.root / "x.txt").write_text("муҳим")
    try:
        Store.reset(ws_probe)
        check("REAL папкасини тозалаш (reset) ТАҚИҚЛАНГАН", False)
    except core.PolicyViolation as e:
        check("REAL папкасини тозалаш (reset) ТАҚИҚЛАНГАН ва файл сақланди", e.code == "real_reset_forbidden"
              and (ws_probe / "x.txt").exists())
    check("REAL папкасида REAL белгиси бор, TEST белгиси йўқ", (ws_probe / "REAL_WORKSPACE.txt").exists()
          and not (ws_probe / "TEST_SANDBOX.txt").exists())

    print("REAL-2. Маълумот йўқ/тайёр эмас: ўйлаб топилмайди")
    d_empty = fixture("d_empty", [], [])
    r = validate_real_data(d_empty)
    check("Бўш маълумот: Marketing/Sales тайёр эмас", not r["ready_marketing"] and not r["ready_sales"], r["need_for_marketing"])
    d_testkb = fixture("d_testkb", [ent("KB-BRAND-VOICE", "brand", "TEST", {"tone": "x"}, dc="test")], [])
    r = validate_real_data(d_testkb)
    check("Валидатор TEST маълумотини REAL'да хато деб топади", any("data_class" in x for x in r["errors"]), r["errors"])
    d_tpl = fixture("d_tpl", json.loads((tmp / "d_empty" / "kb.template.json").read_text(encoding="utf-8"))["entries"], [])
    for e_ in json.loads((tmp / "d_tpl" / "kb.json").read_text(encoding="utf-8"))["entries"]:
        e_["status"] = "approved"                               # __FILL__ тўлдирилмаган, лекин 'approved'
    (tmp / "d_tpl" / "kb.json").write_text(json.dumps({"entries": [dict(e_, status="approved") for e_ in json.loads(
        (tmp / "d_empty" / "kb.template.json").read_text(encoding="utf-8"))["entries"]]}, ensure_ascii=False), encoding="utf-8")
    r = validate_real_data(d_tpl)
    check("Тўлдирилмаган шаблон (__FILL__) 'approved' бўлса ҳам рад этилади", not r["ready_marketing"]
          and any("__FILL__" in x for x in r["errors"]), r["errors"][:2])

    with mock.patch.object(llmmod.subprocess, "run", fake_cli):
        e = envmod.build_env("real", mode="llm", base_dir=tmp / "ws_empty", data_dir=d_empty, llm_budget=40)
        rep = e.ceo.request({"text": TEXT, "requested_by": "OWNER"})
        par = e.store.get_task(rep["parent_task_id"])
        check("Курс йўқ: вазифа 'Blocked', савол REAL файлини кўрсатади, агентлар ишламади (макс. 1 та тушуниш чақируви)",
              par["status"] == "Blocked" and "real/data/kb.json" in " ".join(par["open_questions"]) and len(prompts) <= 1
              and not [t for t in e.store.all_tasks() if t["kind"] == "work"],
              (par["status"], par["open_questions"], len(prompts)))

        print("REAL-3. Ҳақиқий маълумот (синтетик фикстура) билан тўлиқ оқим")
        d_ok = fixture("d_ok", KB, LEADS)
        check("Фикстура: Marketing ва Sales тайёр", validate_real_data(d_ok)["ready_marketing"]
              and validate_real_data(d_ok)["ready_sales"])
        e = envmod.build_env("real", mode="llm", base_dir=tmp / "ws_ok", data_dir=d_ok, llm_budget=40)
        rep = e.ceo.request({"text": TEXT, "requested_by": "OWNER"})
        tasks = {t["task_type"]: t for t in e.store.all_tasks() if t["kind"] == "work"}
        st = {k: v["status"] for k, v in tasks.items()}
        check("Marketing ва Sales вазифалари REAL маълумот билан тайёр бўлди, ташқи ишлар тасдиқ кутади",
              st == {"draft_content_plan": "Awaiting_Approval", "qualify_leads": "Done", "draft_followup": "Awaiting_Approval"}, st)
        posts = tasks["draft_content_plan"]["output"]["posts"]
        msgs = tasks["draft_followup"]["output"]["messages"]
        alltext = json.dumps([posts, msgs], ensure_ascii=False)
        check("Чиқишларда TEST/ТЕСТ ёзуви ва сохта канал йўқ", "TEST" not in alltext.upper().replace("CONTEXT", "")
              and "ТЕСТ" not in alltext and all(p["channel"] in ("Instagram", "Telegram") for p in posts), alltext[:200])
        check("Хабарлар фақат hot/warm лидлар учун, ҳар бири 1 марта", len({m["lead_id"] for m in msgs}) == len(msgs) > 0)
        check("Ҳамма чиқиш data_class='real'", all(t["data_class"] == "real" for t in e.store.all_tasks()))
        joined = "\n".join(prompts)
        check("LLM промптларида 'ТЕСТ/TEST' режим белгиси йўқ", "ТЕСТ" not in joined and "TEST" not in joined.replace("CONTEXT", ""),
              re.findall(r".{20}(?:ТЕСТ|TEST).{20}", joined)[:2])
        leak = [x for x in ("+998 90 123", "@mail.uz", "Синтетик Исм") if x in joined]
        check("Лид алоқа маълумоти (телефон, почта, исм) LLM'га ҲЕЧ ҚАЧОН чиқмади (эркин матндагиси ҳам)", not leak, leak)
        check("Эркин матндаги телефон/почта яширилган ([яширилди])", "[яширилди]" in joined)
        check("Бутун топшириқ учун LLM чақируви 5 тадан ошмади (4 вазифа + 1 умумий ҳисобот)", len(prompts) <= 5, len(prompts))

        print("REAL-4. Ташқи ҳаракатлар: фақат инсон тасдиғи билан, ҳеч нарса юборилмайди")
        aps = sorted(a.stem for a in (e.store.root / "approvals").glob("AP-*.json"))
        check("Ташқи ҳаракатлар учун 2 та тасдиқ сўрови (пост, мижозга хабар)", len(aps) == 2, aps)
        check("Тасдиқсиз чиқиш қутиси бўш", len(e.store.outbox()) == 0)
        try:
            e.gate.decide(aps[0], "approve", "TEST-HUMAN")
            check("TEST-HUMAN REAL тасдиғини бера олмайди", False)
        except core.PermissionDenied:
            check("TEST-HUMAN REAL тасдиғини бера олмайди", True)
        try:
            e.gate.decide(aps[0], "approve", "ai_ceo")
            check("Агент тасдиқ бера олмайди", False)
        except core.PermissionDenied:
            check("Агент (ai_ceo) тасдиқ бера олмайди", True)
        e.gate.policy["external_channels"]["telegram"] = True       # файлда канал ёқилган ҳолат (адаптер йўқ)
        for a in aps:
            e.gate.decide(a, "approve", "OWNER", "тест")
            e.ceo.apply_decision(a)
            e.ceo.execute_release(a)
        out = e.store.outbox()
        check("Тасдиқдан кейин матнлар 'юборилмаган' навбатда", len(out) == len(posts) + len(msgs), len(out))
        check("Ҳар бир ёзув: sent=False, published=False, simulated=False",
              all(o["sent"] is False and o["published"] is False and o["simulated"] is False for o in out))
        check("Ёзувда 'ЮБОРИЛМАГАН' белгиси бор", all("ЮБОРИЛМАГАН" in o["note"] for o in out))
        check("Канал ёқилган бўлса ҳам (адаптер йўқ) ҳеч нарса юборилмади, хато журналланди",
              all(o["sent"] is False for o in out) and any("адаптери йўқ" in x["description"] for x in e.store.read_log("errors")))
        res = e.ceo.execute_release(aps[0])
        check("Ишлатилган тасдиқ қайта ишлатилмайди", res["released"] is False and res["reason"] == "already_used")
        check("Журнал занжирлари бутун", all(e.store.verify_chain(n)[0] for n in
              ("task_log", "messages", "errors", "approval_log", "outbox", "llm_calls")))

        print("REAL-5. Сохта маълумот манбалари REAL'га кирмайди")
        rep2 = e.ceo.request({"text": "Намуна Академия Курси учун 14 кун ичида 7 та ариза йиғиш режаси, трендлар асосида",
                              "requested_by": "OWNER"})
        p2 = e.store.get_task(rep2["parent_task_id"])
        t2 = [t for t in e.store.all_tasks() if t["parent_task_id"] == p2["task_id"] and t["task_type"] == "draft_content_plan"][0]
        check("Тренд манбаси уланмаган: сохта тренд ўрнига вазифа тўхтайди (Blocked)",
              t2["status"] == "Blocked" and "TEST-тренд" not in json.dumps(t2, ensure_ascii=False), t2["status"])

        print("REAL-6. Лидлар йўқ")
        d_nol = fixture("d_nol", KB, [])
        e3 = envmod.build_env("real", mode="llm", base_dir=tmp / "ws_nol", data_dir=d_nol)
        e3.ceo.request({"text": TEXT, "requested_by": "OWNER"})
        q = [t for t in e3.store.all_tasks() if t["task_type"] == "qualify_leads"][0]
        check("Лид маълумоти йўқ: Sales вазифаси ўйлаб топмайди, савол беради (Blocked)",
              q["status"] == "Blocked" and q["block_reason"] == "no_leads", (q["status"], q["block_reason"]))

        print("REAL-7. Ёпиқ тармоқ: агент/ядро кодида тармоқ кутубхонаси йўқ; фақат 3 та Telegram модули")
        pat = r"^\s*(?:import|from)\s+(requests|urllib|socket|http|smtplib|ftplib|webbrowser|aiohttp|httpx|telegram|telebot)\b"
        NET_OK = {"telegram_api.py", "telegram_bot.py", "office_notify.py"}      # ягона рухсат этилган: Telegram Bot API (фақат эгага ва битта гуруҳга)
        bad, net_files = [], set()
        for f in (BASE / "src" / "aico").glob("*.py"):
            hits = re.findall(pat, f.read_text(encoding="utf-8"), re.M)
            if hits and f.name in NET_OK:
                net_files.add(f.name)
            else:
                bad += ["%s:%s" % (f.name, x) for x in hits]
        check("Агент/ядро кодида (ceo, agents, office, tools...) тармоқ кутубхонаси йўқ", not bad, bad)
        hosts = set()
        for n in NET_OK:
            hosts |= set(re.findall(r"https?://([\w.-]+)", (BASE / "src" / "aico" / n).read_text(encoding="utf-8")))
        check("Telegram модуллари фақат api.telegram.org га мурожаат қилади", hosts <= {"api.telegram.org", "127.0.0.1"}, sorted(hosts))   # 127.0.0.1 — фақат хабар матнидаги локал панел манзили
    bad = [r for r in RESULTS if not r[1]]
    print("WORKER_SUMMARY %d %d" % (len(RESULTS), len(bad)))
    print("WORKER_JSON " + json.dumps(RESULTS, ensure_ascii=False, default=str))
    sys.exit(1 if bad else 0)


def main():
    tmp = tempfile.mkdtemp(prefix="aico_real_fixture_")
    env = dict(os.environ, AICO_MODE="real", PYTHONUTF8="1")
    p = subprocess.run([sys.executable, __file__, "--worker", tmp], env=env, capture_output=True, text=True,
                       encoding="utf-8")
    lines = []
    results = []
    for ln in p.stdout.splitlines():
        if ln.startswith("WORKER_JSON "):
            results = json.loads(ln[len("WORKER_JSON "):])
        elif not ln.startswith("WORKER_SUMMARY"):
            print(ln)
    if p.stderr.strip():
        print(p.stderr[-1500:])
    # ---- TEST жараёни томондан: REAL папкасини очмаслик
    sys.path.insert(0, str(BASE / "src"))
    from aico import core
    from aico.storage import Store
    print("TEST-томон. TEST жараёни REAL папкасини очмайди")
    try:
        Store(Path(tmp) / "ws_ok")
        results.append(("TEST жараёни REAL иш папкасини очмайди", False, ""))
        print("  ✗ TEST жараёни REAL иш папкасини очмайди")
    except core.PolicyViolation as e:
        ok = e.code == "mode_mix"
        results.append(("TEST жараёни REAL иш папкасини очмайди", ok, e.code))
        print("  %s TEST жараёни REAL иш папкасини очмайди" % ("✓" if ok else "✗"))
    real_ws = BASE / "real" / "workspace"
    ok = not (BASE / "runtime" / "dashboard" / "REAL_WORKSPACE.txt").exists()
    results.append(("TEST иш папкасида REAL белгиси йўқ", ok, ""))
    print("  %s TEST иш папкасида REAL белгиси йўқ" % ("✓" if ok else "✗"))
    bad = [r for r in results if not r[1]]
    print("=" * 70)
    print("Жами текширув: %d, ўтди: %d, ўтмади: %d" % (len(results), len(results) - len(bad), len(bad)))
    for n, _, ev in bad:
        print("  ✗", n, "→", str(ev)[:300])
    (BASE / "reports").mkdir(exist_ok=True)
    (BASE / "reports" / "real_mode_report.md").write_text(
        "# TEST/REAL ажратиш ва REAL хавфсизлик тест ҳисоботи\n\nҲақиқий Claude чақирилмаган (сохта CLI), маълумот синтетик фикстура.\n\n" +
        "\n".join("- %s %s" % ("✓" if ok else "✗ ЎТМАДИ:", n) for n, ok, _ in results) + "\n", encoding="utf-8")
    sys.exit(1 if bad or p.returncode not in (0, 1) else 0)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        main()
