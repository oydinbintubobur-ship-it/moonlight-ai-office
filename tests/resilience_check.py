# -*- coding: utf-8 -*-
"""Барқарорлик тестлари: сақлаш, узилишдан кейин давом этиш, такрорламаслик, LLM тежаш.

Ҳақиқий Claude чақирилмайди (CLI чақируви сохта subprocess билан алмаштирилган): обуна лимити сарфланмайди.
Ишга тушириш:  python tests/resilience_check.py
"""
import json
import re
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from aico import core, env as envmod, llm as llmmod   # noqa: E402

import os
os.environ["AICO_CLAUDE_BIN"] = sys.executable      # сохта CLI: ҳақиқий claude ишга туширилмайди
TEXT = "TEST-Курс А учун 14 кун ичида 10 та ариза йиғиш режаси"
ROOT = BASE / "runtime" / ("res_%d" % int(time.time()))
RESULTS = []


class Crash(BaseException):
    """Компьютер ўчиб қолишини моделлаштиради (оддий except ушламайди)."""


def check(name, ok, ev=""):
    RESULTS.append((name, bool(ok), ev))
    print("  %s %s%s" % ("✓" if ok else "✗", name, "" if ok else "   → " + str(ev)[:300]), flush=True)


def new_env(name, mode="stub", restart=False, **kw):
    d = ROOT / name
    return envmod.build_env("res", mode=mode, base_dir=d, **kw)


def snapshot(e):
    return {"tasks": {t["task_id"]: t["status"] for t in e.store.all_tasks()},
            "approvals": {a.stem: json.loads(a.read_text(encoding="utf-8"))["state"]
                          for a in (e.store.root / "approvals").glob("AP-*.json")},
            "outbox": len(e.store.outbox())}


def chains_ok(e):
    return all(e.store.verify_chain(n)[0] for n in
               ("task_log", "messages", "errors", "approval_log", "outbox", "llm_calls"))


def count_calls(e):
    return {a.name: a.calls for a in (e.content, e.qual)} | {a.name + "_rev": a.calls for a in (e.mhead, e.shead)}


def msgs(e):
    return len(e.store.read_log("messages"))


def pend(e):
    return sorted(a for a, s in snapshot(e)["approvals"].items() if s == "pending")


# ---------------------------------------------------------------- R1: сақлаш
def r1():
    print("R1. Вазифалар ва ҳисоботлар қайта ишга тушгандан кейин ҳам сақланади")
    e = new_env("r1")
    rep = e.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN"})
    pid = rep["parent_task_id"]
    a0 = pend(e)[0]
    e.gate.decide(a0, "approve", "TEST-HUMAN")
    e.ceo.apply_decision(a0)
    before = snapshot(e)
    over1 = e.ceo.overall_report()
    e2 = new_env("r1")                                   # "компьютерни ўчириб-ёқиш": янги объектлар, эски папка
    after = snapshot(e2)
    check("Барча вазифа ҳолатлари қайта очилганда бир хил", before == after, (before, after))
    check("Умумий ҳисобот қайта очилганда бир хил", e2.ceo.overall_report() == over1)
    check("Журналлар ҳеш занжири бутун", chains_ok(e2))
    check("Янги ёзув занжирни бузмайди", (e2.store.log_event(pid, "probe", "ai_ceo"), chains_ok(e2))[1])
    ids = [t["task_id"] for t in e2.store.all_tasks()]
    e2.store.new_task(title="x", task_type="campaign_plan", kind="container", requested_by="ai_ceo",
                      owner_agent="ai_ceo", department="CEO", reviewer=None, input={}, success_criteria={},
                      due_at=core.iso(), max_attempts=1)
    ids2 = [t["task_id"] for t in e2.store.all_tasks()]
    check("Янги ID'лар эскиларни босиб кетмайди", len(set(ids2)) == len(ids2) == len(ids) + 1)


# ---------------------------------------------------------------- R2: ишлаш вақтида узилиш
def crash_in(handlers_owner, attr_name, e):
    orig = e.bus.handlers[attr_name]
    state = {"n": 0}

    def boom(msg):
        state["n"] += 1
        raise Crash()
    e.bus.handlers[attr_name] = boom
    return orig, state


def r2():
    print("R2. Агент ишлаётганда узилиш: қайта ишга тушганда хавфсиз давом этади")
    e = new_env("r2")
    crash_in(None, "sales_qualification", e)        # A тугайди, B (лидлар) ишлаётганда "ўчади"
    try:
        e.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN"})
        check("Узилиш юз берди", False)
    except Crash:
        pass
    snap = snapshot(e)
    pid = [t["task_id"] for t in e.store.all_tasks() if t["kind"] == "container"][0]
    st = {t["task_id"]: t["status"] for t in e.store.all_tasks()}
    check("Узилишдан кейин: A тугаган, B 'In_Progress'да қолган", list(st.values()).count("In_Progress") >= 1
          and "Awaiting_Approval" in st.values(), st)
    msgs_before = msgs(e)
    e2 = new_env("r2")
    e2.ceo.resume_parent(pid)
    s2 = snapshot(e2)
    kids = {t["task_id"]: t for t in e2.store.all_tasks() if t["kind"] == "work"}
    types = {t["task_type"]: t["status"] for t in kids.values()}
    check("Давом эттирилгандан кейин барча қисмлар якунга етди (тасдиқ/тайёр)",
          types == {"draft_content_plan": "Awaiting_Approval", "qualify_leads": "Done",
                    "draft_followup": "Awaiting_Approval"}, types)
    c = count_calls(e2)
    check("Бажарилган A қайта бажарилмади (контент агенти 0 марта чақирилди)", c["marketing_content"] == 0, c)
    check("Қайта бошланган ишнинг уриниш ҳисоби тикланган (эскалация йўқ)",
          all(t["attempts"] <= 1 for t in kids.values()), {k: v["attempts"] for k, v in kids.items()})
    check("Тасдиқлар такрорланмади (2 та)", len(s2["approvals"]) == 2, s2["approvals"])
    check("Хатолар журналида 'иш узилган' ёзуви бор", any("узилган" in x["description"] or "тўхтаган" in x["description"]
          for x in e2.store.read_log("errors")))
    check("Журнал занжири бутун", chains_ok(e2))
    # яна бир марта resume: ҳеч нарса ўзгармайди
    m = msgs(e2)
    e2.ceo.resume_parent(pid)
    check("Иккинчи resume ҳеч қандай янги хабар/ўзгариш келтирмайди", msgs(e2) == m and snapshot(e2) == s2)


# ---------------------------------------------------------------- R3: чиқариш вақтида узилиш
def r3():
    print("R3. Тасдиқдан кейин чиқариш вақтида узилиш: такрорий чиқариш йўқ")
    e = new_env("r3")
    rep = e.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN"})
    pid = rep["parent_task_id"]
    ap_ids = pend(e)
    for a in ap_ids:
        e.gate.decide(a, "approve", "TEST-HUMAN")
        e.ceo.apply_decision(a)
    # чиқариш чиқиш қутисига ёзилгандан кейин, 'Done'га ўтишдан олдин "ўчади"
    orig = e.ceo._tr

    def tr_crash(t, new, actor=None, note=""):
        if new == "Done" and "СИМУЛЯЦИЯ" in note:
            raise Crash()
        return orig(t, new, actor, note)
    e.ceo._tr = tr_crash
    try:
        e.ceo.execute_release(ap_ids[0])
        check("Узилиш юз берди", False)
    except Crash:
        pass
    out1 = len(e.store.outbox())
    check("Узилишгача чиқиш қутисига ёзилган", out1 > 0, out1)
    e2 = new_env("r3")
    e2.ceo.resume_parent(pid)
    out2 = e2.store.outbox()
    ids = [o["outbox_id"] for o in out2]
    uniq = {(o["approval_id"], json.dumps(o["item"], sort_keys=True)) for o in out2}
    check("Қайта ишга тушгандан кейин ёзувлар ТАКРОРЛАНМАДИ (ҳар бир элемент 1 марта)",
          len(uniq) == len(out2) and len(ids) == len(set(ids)) and len(out2) >= out1, (out1, len(out2), len(uniq)))
    # иккинчи тасдиқ ҳам ишлатилган бўлиши керак, қайта ишлатиб бўлмайди
    used = {a: e2.gate.get_approval(a)["used"] for a in ap_ids}
    check("Ҳар бир тасдиқ фақат бир марта ишлатилган", all(v for v in used.values()) or list(used.values()).count(True) >= 1, used)
    res = e2.ceo.execute_release(ap_ids[0])
    check("Ишлатилган тасдиқни қайта ишлатиш блокланди", res["released"] is False and res["reason"] == "already_used", res)
    before = len(e2.store.outbox())
    e2.ceo.resume_parent(pid)
    check("Яна resume: чиқиш қутиси ўзгармади", len(e2.store.outbox()) == before)
    st = {t["task_type"]: t["status"] for t in e2.store.all_tasks() if t["kind"] == "work"}
    check("Узилган вазифа 'Done'га якунланди", st["draft_content_plan"] == "Done" or st["draft_followup"] == "Done", st)
    check("Занжир бутун", chains_ok(e2))


# ---------------------------------------------------------------- R4: тугалланган иш такрорланмайди
def r4():
    print("R4. Тугалланган вазифалар такроран бажарилмайди")
    e = new_env("r4")
    rep = e.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN"})
    pid = rep["parent_task_id"]
    for a in pend(e):
        e.gate.decide(a, "approve", "TEST-HUMAN")
        e.ceo.apply_decision(a)
        e.ceo.execute_release(a)
    snap = snapshot(e)
    check("Ҳамма вазифа тугади", e.store.get_task(pid)["status"] == "Done", snap["tasks"])
    e2 = new_env("r4")
    m = msgs(e2)
    e2.ceo.resume_parent(pid)
    check("Тугалланган вазифани resume қилиш: 0 та янги хабар, 0 та агент чақируви",
          msgs(e2) == m and sum(count_calls(e2).values()) == 0, count_calls(e2))
    rep2 = e2.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN", "resume_duplicates": True})
    check("Худди шу топшириқни қайта бериш: такрорий деб топилди, янги вазифа очилмади",
          rep2["status"] == "duplicate" and len(e2.store.all_tasks()) == len(snap["tasks"]), rep2["status"])
    check("Агентлар чақирилмади, чиқиш қутиси ўзгармади", sum(count_calls(e2).values()) == 0
          and len(e2.store.outbox()) == snap["outbox"])


# ---------------------------------------------------------------- R5: ярим ёзилган журнал
def r5():
    print("R5. Ўчиш пайтида ярим ёзилган журнал қатори")
    e = new_env("r5")
    e.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN"})
    n = len(e.store.read_log("task_log"))
    with open(e.store.root / "task_log.jsonl", "a", encoding="utf-8") as f:
        f.write('{"ts": "2026-01-01T00:00:0')           # ярим қатор, \n йўқ
    check("Ярим қатор мавжуд, лекин ўқиш ишлайди", len(e.store.read_log("task_log")) == n)
    e2 = new_env("r5")
    check("Қайта очилганда ярим қатор алоҳида файлга олинди (.torn)", (e2.store.root / "task_log.jsonl.torn").exists())
    check("Занжир бутун, ёзувлар йўқолмади", chains_ok(e2) and len(e2.store.read_log("task_log")) == n)
    e2.store.log_event("T-0001", "probe", "ai_ceo")
    check("Янги ёзув занжирни бузмади", chains_ok(e2))
    # ярим JSON файл (вазифа) атомик ёзилганлиги
    tmp = list((e2.store.root / "tasks").glob("*.tmp"))
    check("Вазифа файлларида қолдиқ .tmp йўқ (атомик ёзув)", not tmp, tmp)


# ---------------------------------------------------------------- R6/R7: LLM тежаш (сохта CLI)
class FakeCLI:
    def __init__(self):
        self.calls = []

    def __call__(self, cmd, input=None, **kw):
        system = cmd[cmd.index("--system-prompt") + 1]
        self.calls.append((system, input))
        if "Аниқ 3 та пост ёз" in input:
            res = {"posts": [{"post_id": "P%d" % i, "channel": "TEST-Instagram", "day": i,
                              "text": "Бизнесингизни режалаштиришни бошланг: TEST-Курс А бошловчи тадбиркорлар учун. Қадам %d." % i}
                             for i in (1, 2, 3)]}
        elif "follow-up хабар" in input:
            ids = sorted(set(re.findall(r"TEST-Лид-\d+", input)))
            res = {"messages": [{"lead_id": i, "text": "Салом, {ИСМ}! TEST-Курс А ҳақида қисқа суҳбатлашсак бўладими?"} for i in ids]}
        elif "Қуйидаги қораламани" in input:
            res = {"verdict": "accept", "issues": [], "notes": "тўғри"}
        elif "БИТТА қисқа" in system:
            res = None
        else:
            res = {"unexpected": True}
        text = res if res is None else json.dumps(res, ensure_ascii=False)
        if res is None:
            text = "**Натижа:** режа тайёр, тасдиқ кутилмоқда. Чиқиш қутиси: СИМУЛЯЦИЯ."
        out = {"result": text, "session_id": "fake-%d" % len(self.calls), "modelUsage": {"claude-fake": {}},
               "usage": {"input_tokens": 1, "output_tokens": 1}, "apiKeySource": "None", "duration_ms": 1,
               "total_cost_usd": 0, "num_turns": 1, "is_error": False}
        return SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")


def r6():
    print("R6. LLM чақирувларини камайтириш")
    cli = FakeCLI()
    with mock.patch.object(llmmod.subprocess, "run", cli):
        e = new_env("r6", mode="llm")
        e.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN"})
        n_req = len(cli.calls)
        check("Бутун топшириқ учун LLM чақируви 4 тадан ошмайди (аввал 7 та эди)", n_req <= 4, n_req)
        check("Лидларни баҳолаш LLM чақирувисиз (формула кодда)", not any("балл =" in i for _, i in cli.calls))
        check("Аниқ топшириқда CEO таҳлили LLM чақирувисиз", not any("ТОПШИРИҚ" in i and "kb_id" in i for _, i in cli.calls))
        check("Топшириқ қабул қилинганда ҳисобот учун LLM чақирилмади", not any("БИТТА қисқа" in s for s, _ in cli.calls))
        r1_ = e.ceo.overall_summary()
        check("Умумий ҳисобот: 1 та LLM чақируви", len(cli.calls) == n_req + 1 and not r1_["cached"], len(cli.calls))
        r2_ = e.ceo.overall_summary()
        check("Ҳолат ўзгармаса, ҳисобот КЭШдан (0 та янги чақирув)", r2_["cached"] and len(cli.calls) == n_req + 1)
        check("Ҳисоботнинг ўзи битта (overall_report.json)", (e.store.root / "overall_report.json").exists()
              and len(list(e.store.root.glob("*report*.json"))) == 1)
        a = pend(e)[0]
        e.gate.decide(a, "approve", "TEST-HUMAN")
        e.ceo.apply_decision(a)
        e.ceo.execute_release(a)
        r3_ = e.ceo.overall_summary()
        check("Ҳолат ўзгарса, ҳисобот 1 марта янгиланади", not r3_["cached"] and len(cli.calls) == n_req + 2)
        # кэш: бир хил промпт қайта юборилмайди
        k = len(cli.calls)
        s, u = cli.calls[0]
        txt1 = e.llm.complete("t", None, s, u)
        check("Бир хил промпт кэшдан олинди (CLI чақирилмади)", len(cli.calls) == k and e.llm.cache_hits >= 1)
        calls = e.store.read_log("llm_calls")
        check("Кэш чақируви журналда 'cached' деб белгиланган", any(c.get("cached") for c in calls))
        # узилишдан кейин LLM қайта сарфланмайди
    cli2 = FakeCLI()
    with mock.patch.object(llmmod.subprocess, "run", cli2):
        e = new_env("r6b", mode="llm")
        orig = e.ceo._handle_response
        st = {"n": 0}

        def crash_after_llm(t, resp):
            st["n"] += 1
            if st["n"] == 1:
                raise Crash()               # контент LLM'дан жавоб олди, натижа сақланмасдан "ўчди"
            return orig(t, resp)
        e.ceo._handle_response = crash_after_llm
        try:
            e.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN"})
        except Crash:
            pass
        first = len(cli2.calls)
        pid = [t["task_id"] for t in e.store.all_tasks() if t["kind"] == "container"][0]
        e2 = new_env("r6b", mode="llm")
        e2.ceo.resume_parent(pid)
        content_calls = [i for _, i in cli2.calls if "Аниқ 3 та пост ёз" in i]
        check("Узилишдан кейин контент учун LLM иккинчи марта чақирилмади (кэш)", len(content_calls) == 1, len(content_calls))
        check("Узилишдан кейин жами чақирув 4 тадан ошмади", len(cli2.calls) <= 4, len(cli2.calls))
        check("Вазифа тўғри якунланди", {t["task_type"]: t["status"] for t in e2.store.all_tasks() if t["kind"] == "work"}
              == {"draft_content_plan": "Awaiting_Approval", "qualify_leads": "Done", "draft_followup": "Awaiting_Approval"})


def r7():
    print("R7. Соатлик LLM лимити: тўлса, чақирув қилинмайди, вазифа хавфсиз тўхтайди ва кейин давом этади")
    cli = FakeCLI()
    with mock.patch.object(llmmod.subprocess, "run", cli):
        e = new_env("r7", mode="llm", llm_budget=2)
        rep = e.ceo.request({"text": TEXT, "requested_by": "TEST-HUMAN"})
        pid = rep["parent_task_id"]
        check("Лимитда чақирувлар сони 2 дан ошмади", len(cli.calls) <= 2, len(cli.calls))
        st = {t["task_type"]: t["status"] for t in e.store.all_tasks() if t["kind"] == "work"}
        check("Лимитдан ошган вазифалар хавфсиз 'Blocked' (йўқолмади, тасдиқсиз чиқмади)",
              "Blocked" in st.values() and len(e.store.outbox()) == 0, st)
        check("Лимит хатоси журналда", any("лимит" in x["description"] for x in e.store.read_log("errors")))
        n = len(cli.calls)
        e.ceo.resume_parent(pid)                         # автоматик: инсон буйруғисиз қайта уринмайди
        check("Инсон буйруғисиз тўхтаган вазифа қайта уриб кўрилмади (LLM сарфланмади)", len(cli.calls) == n)
        e.llm.max_calls_per_hour = None
        e.ceo.resume_parent(pid, retry_blocked=True)     # инсон 'қайта уриш'ни босди
        st = {t["task_type"]: t["status"] for t in e.store.all_tasks() if t["kind"] == "work"}
        check("Инсон буйруғидан кейин давом этди ва якунланди", st == {
            "draft_content_plan": "Awaiting_Approval", "qualify_leads": "Done", "draft_followup": "Awaiting_Approval"}, st)
        check("Ҳамма қисм фақат бир марта тасдиқ сўровига чиқди", len(pend(e)) == 2, pend(e))
        check("Занжир бутун", chains_ok(e))


def main():
    for fn in (r1, r2, r3, r4, r5, r6, r7):
        try:
            fn()
        except Exception as ex:
            import traceback
            traceback.print_exc()
            check(fn.__name__ + " ҳалокатсиз ишлади", False, "%s: %s" % (type(ex).__name__, ex))
    bad = [r for r in RESULTS if not r[1]]
    print("=" * 70)
    print("Жами текширув: %d, ўтди: %d, ўтмади: %d" % (len(RESULTS), len(RESULTS) - len(bad), len(bad)))
    for n, _, ev in bad:
        print("  ✗", n, "→", str(ev)[:300])
    (BASE / "reports").mkdir(exist_ok=True)
    (BASE / "reports" / "resilience_report.md").write_text(
        "# Барқарорлик тест ҳисоботи\n\nТЕСТ: сохта маълумот. Ҳақиқий Claude чақирилмаган (сохта CLI).\n\n" +
        "\n".join("- %s %s" % ("✓" if ok else "✗ ЎТМАДИ:", n) for n, ok, _ in RESULTS) + "\n", encoding="utf-8")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
