# -*- coding: utf-8 -*-
"""AI CEO: топшириқни тушуниш, режалаштириш, тақсимлаш, текширув, тасдиқ сўровлари, ҳисобот."""
import datetime
import re

from . import core
from .core import BANNER
from .workflow import transition

WORKER_ACTIONS = {"draft_content_plan": "publish_ad", "draft_followup": "send_customer_message"}


class CEO:
    name = "ai_ceo"

    def __init__(self, store, kb, gate, bus, tools, vault):
        self.store, self.kb, self.gate, self.bus, self.tools, self.vault = store, kb, gate, bus, tools, vault

    # ------------------------------------------------------------ ёрдамчилар
    def _tr(self, t, new, actor=None, note=""):
        return transition(self.store, t, new, actor or self.name, note)

    def _send(self, mtype, to, task, payload):
        corr = (task.get("parent_task_id") or task["task_id"]) if task else None
        tid = task["task_id"] if task else None
        return self.bus.send(self.bus.new_message(mtype, self.name, to, tid, corr, payload))

    def _mk(self, parent, title, task_type, owner, reviewer, dept, inp, success,
            outward=None, depends=None, due_at=None):
        t = self.store.new_task(
            title=title, task_type=task_type, kind="work",
            parent_task_id=parent["task_id"] if parent else None,
            requested_by=self.name, owner_agent=owner, department=dept, reviewer=reviewer,
            input=dict(inp, type=task_type), success_criteria=success, depends_on=depends or [],
            outward_action=outward, due_at=due_at, max_attempts=self.gate.policy.get("max_attempts_default", 2))
        if outward:
            t["approval_required"] = True
            t["approval_reason"] = self.gate.rule(outward)["reason"]
            self.store.save_task(t)
        self._tr(t, "Planned")
        return t

    # ------------------------------------------------------------ топшириқни тушуниш
    def interpret(self, text):
        course = self.kb.course_by_text(text)
        m = re.search(r"(\d+)\s*та\s*ариза", text)
        d = re.search(r"(\d+)\s*кун", text)
        low = text.lower()
        return {
            "course_kb_id": course["kb_id"] if course else None,
            "target": int(m.group(1)) if m else None,
            "deadline_days": int(d.group(1)) if d else 14,
            "include_price": "нарх" in low,
            "use_trends": "тренд" in low,
        }

    # ------------------------------------------------------------ асосий кириш нуқтаси
    def request(self, spec):
        text = spec["text"]
        by = spec.get("requested_by", core.HUMAN_ID)
        plan = self.interpret(text)
        missing = []
        if not plan["course_kb_id"]:
            missing.append("Қайси курс (маҳсулот) учун? Билим базасида тасдиқланган курс номини кўрсатинг."
                           + ("" if core.TEST_MODE else " (REAL: real/data/kb.json да тасдиқланган курс бўлиши шарт.)"))
        if not plan["target"]:
            missing.append("Мақсад рақами қанча (масалан, неча та ариза) ва қайси муддатда?")
        due = core.iso(core.now() + datetime.timedelta(days=plan["deadline_days"]))
        title = "Раҳбар топшириғи: " + text[:70]

        if missing:
            parent = self.store.new_task(
                title=title, task_type="campaign_plan", kind="container", requested_by=by,
                owner_agent=self.name, department="CEO", reviewer=None, input={"text": text, "plan": plan},
                success_criteria={}, due_at=due, max_attempts=1, block_reason="needs_clarification",
                open_questions=missing)
            self._tr(parent, "Blocked", note="топшириқ ноаниқ")
            self._send("clarification_request", "human", parent,
                       {"questions": missing, "reason": "ambiguous_request"})
            return self._finish(self.report(parent["task_id"], status="needs_clarification"))

        key = core.chash({"type": "campaign_plan", "plan": plan, "date": core.today().isoformat(),
                          "data_class": core.DATA_CLASS})[:16]
        existing = self.store.find_key(key)
        if existing:
            self.store.log_error("duplicate", "паст", existing, self.name,
                                 "Такрорий топшириқ: %s билан бир хил (калит %s)" % (existing, key),
                                 "янги вазифа очилмади, мавжуд натижа кўрсатилди", resolved=True)
            if spec.get("resume_duplicates"):
                self.resume_parent(existing)      # тугалланмаган бўлса, хавфсиз давом эттирилади
            return self._finish(self.report(existing, status="duplicate"))

        parent = self.store.new_task(
            title=title, task_type="campaign_plan", kind="container", requested_by=by,
            owner_agent=self.name, department="CEO", reviewer=None, input={"text": text, "plan": plan},
            success_criteria={"target_applications": plan["target"]}, due_at=due, max_attempts=1,
            idempotency_key=key)
        self.store.register_key(key, parent["task_id"])
        if spec.get("on_parent"):
            spec["on_parent"](parent["task_id"])
        self._execute(parent["task_id"])
        return self._finish(self.report(parent["task_id"]))

    # ------------------------------------------------------------ режалаштириш ва давом эттириш
    def _create_children(self, parent):
        plan, due = parent["input"]["plan"], parent["due_at"]
        course_id = plan["course_kb_id"]
        a = self._mk(parent, "Контент режаси ва постлар қоралама", "draft_content_plan",
                     "marketing_content", "marketing_head", "Marketing",
                     {"course_kb_id": course_id, "target": plan["target"], "deadline_days": plan["deadline_days"],
                      "include_price": plan["include_price"], "use_trends": plan["use_trends"]},
                     {"min_posts": 3}, outward="publish_ad", due_at=due)
        b = self._mk(parent, "Лидларни квалификация қилиш", "qualify_leads",
                     "sales_qualification", "sales_head", "Sales", {}, {}, due_at=due)
        self._mk(parent, "Follow-up хабарлар қоралама", "draft_followup",
                 "sales_qualification", "sales_head", "Sales", {"course_kb_id": course_id},
                 {"min_messages": 1}, outward="send_customer_message",
                 depends=[b["task_id"]], due_at=due)

    def _execute(self, parent_id):
        """Янги ва давом эттириладиган вазифалар учун ЯГОНА йўл."""
        parent = self.store.get_task(parent_id)
        if parent["status"] == "Created":
            self._tr(parent, "Planned")
            parent = self.store.get_task(parent_id)
        if parent["status"] == "Planned":
            self._tr(parent, "In_Progress")
        if not [t for t in self.store.all_tasks() if t["parent_task_id"] == parent_id]:
            self._create_children(self.store.get_task(parent_id))
        self.resume_parent(parent_id)

    OK_DEP = ("Accepted", "Awaiting_Approval", "Approved", "Done")

    def resume_parent(self, parent_id, retry_blocked=False):
        """Тугалланмаган вазифани КЕЙИНГИ ҚАДАМДАН давом эттиради. Бажарилган ишни такрорламайди.

        retry_blocked=True: инструмент/лимит сабабли тўхтаганларни (tool_failure) инсон буйруғи билан қайта уриб кўради."""
        p = self.store.get_task(parent_id)
        if p["status"] in core.TERMINAL:
            return self.store.get_task(parent_id)["status"]
        if p["status"] == "Blocked" and p["block_reason"] == "child_blocked" and retry_blocked:
            self._tr(p, "In_Progress", note="инсон буйруғи билан қайта уриниш")
        self._reconcile_approvals(parent_id)
        kids = sorted([t for t in self.store.all_tasks() if t["parent_task_id"] == parent_id],
                      key=lambda t: t["task_id"])
        by_id = {t["task_id"]: t for t in kids}
        for k in kids:
            t = self.store.get_task(k["task_id"])
            st = t["status"]
            if st in core.TERMINAL:
                continue
            if t["depends_on"]:
                dep = self.store.get_task(t["depends_on"][0])
                if dep["status"] not in self.OK_DEP:
                    if dep["status"] in ("Planned", "Assigned", "Created", "In_Progress"):
                        continue
                    if st in ("Planned", "Created"):
                        t["block_reason"] = "dependency_not_ready:%s" % dep["task_id"]
                        self.store.save_task(t)
                        if st == "Created":
                            self._tr(t, "Planned")
                            t = self.store.get_task(t["task_id"])
                        self._tr(t, "Blocked", note="B тайёр эмас")
                    continue
                t["input"]["scored"] = dep["output"]["scored"]
                self.store.save_task(t)
            self._resume_task(t["task_id"], retry_blocked)
        self._open_approvals(parent_id)
        self.finalize_parent(parent_id)
        return self.store.get_task(parent_id)["status"]

    def _resume_task(self, tid, retry_blocked=False):
        t = self.store.get_task(tid)
        st = t["status"]
        if st == "Created":
            self._tr(t, "Planned")
            st = "Planned"
        if st in ("Planned", "Assigned", "Revision_Requested"):
            self.run_task(tid)
        elif st == "In_Progress":
            # компьютер/дастур ўчиб қолган: агент ишлаётган эди. Натижа йўқ, уриниш ҳисобга олинмайди.
            self.store.log_error("agent_failure", "паст", tid, "system",
                                 "Иш узилган (дастур тўхтаган); хавфсиз қайта бошланади", "қайта бошланди", resolved=True)
            t["attempts"] = max(0, t["attempts"] - 1)
            self.store.save_task(t)
            self._tr(self.store.get_task(tid), "Failed", "system", "узилган иш")
            self._tr(self.store.get_task(tid), "Assigned", note="узилишдан кейин қайта бошлаш")
            self.run_task(tid)
        elif st == "Submitted":
            self._tr(t, "In_Review")
            self._finish_review(tid)
        elif st == "In_Review":
            self._finish_review(tid)
        elif st == "Accepted":
            if t["approval_required"]:
                t["approval_state"] = "queued"
                self.store.save_task(t)
                self._tr(t, "Awaiting_Approval", note="тасдиқ навбатда")
            else:
                self._tr(t, "Done")
        elif st == "Failed":
            self._tr(t, "Assigned", note="қайта бошлаш")
            self.run_task(tid)
        elif st == "Escalated" and retry_blocked:
            # инсон буйруғи: лимити тугаган вазифага БИТТА қўшимча уриниш берилади
            t["attempts"] = max(0, t["max_attempts"] - 1)
            t["block_reason"] = None
            self.store.save_task(t)
            self._tr(self.store.get_task(tid), "Assigned", note="инсон буйруғи билан қўшимча уриниш")
            self.run_task(tid)
        elif st == "Blocked" and retry_blocked and t["block_reason"] in ("tool_failure", "reviewer_failure") \
                or (st == "Blocked" and (t["block_reason"] or "").startswith("dependency_not_ready")):
            t["block_reason"] = None
            self.store.save_task(t)
            self._tr(self.store.get_task(tid), "Assigned", note="қайта уриниш")
            self.run_task(tid)
        # Awaiting_Approval / Approved / Blocked / Escalated: инсон қарорини кутади, тегмаймиз

    def _finish_review(self, tid):
        outcome, _ = self._review(self.store.get_task(tid))
        if outcome == "retry":
            self.run_task(tid)

    def _reconcile_approvals(self, parent_id):
        """Қарор берилган-у, ижро тугамай қолган ҳолатларни (узилиш) якунлайди. Бир марталик тасдиқ қайта ишлатилмайди."""
        kids = [t for t in self.store.all_tasks() if t["parent_task_id"] == parent_id]
        seen = set()
        for t in kids:
            aid = t.get("approval_id")
            if not aid or aid in seen:
                continue
            seen.add(aid)
            ap = self.gate.get_approval(aid)
            if ap is None:
                continue
            tasks = [self.store.get_task(i) for i in ap["task_ids"]]
            if ap["state"] in ("approved", "declined") and any(
                    x["status"] == "Awaiting_Approval" and x["approval_state"] == "pending" for x in tasks):
                self.apply_decision(aid)
                ap = self.gate.get_approval(aid)
                tasks = [self.store.get_task(i) for i in ap["task_ids"]]
            if ap["state"] == "approved":
                if ap["used"]:
                    for x in tasks:
                        if x["status"] == "Approved":
                            self._tr(x, "Done", note="чиқариш аввал бажарилган (узилишдан кейин якунланди)")
                elif any(x["status"] == "Approved" for x in tasks):
                    self.execute_release(aid)

    # ------------------------------------------------------------ битта умумий ҳисобот
    def overall_report(self):
        """Раҳбар учун ЯГОНА ҳисобот: барча топшириқлар бўйича (LLM чақирувисиз, кодда ҳисобланган)."""
        parents = sorted([t for t in self.store.all_tasks() if t["kind"] == "container"],
                         key=lambda t: t["task_id"])
        items, pending, needs = [], [], []
        for p in parents:
            r = self.report(p["task_id"])
            items.append({"task_id": p["task_id"], "title": p["title"], "status": p["status"],
                          "tasks": [{"task_id": x["task_id"], "type": x["type"], "status": x["status"]} for x in r["tasks"]],
                          "errors": r["error_count"]})
            pending += [{"approval_id": a, "parent": p["task_id"]} for a in r["pending_approvals"]]
            needs += [dict(n, parent=p["task_id"]) for n in r["needs_human"]]
        counts = {}
        for p in parents:
            counts[p["status"]] = counts.get(p["status"], 0) + 1
        return {"banner": BANNER, "topshiriqlar": len(parents), "holat_soni": counts, "topshiriqlar_royxati": items,
                "tasdiq_kutilmoqda": pending, "rahbardan_kerak": needs,
                "simulyatsiya_chiqish_yozuvlari": len(self.store.outbox())}

    def _finish(self, rep):
        """Ҳисоботни бойитиш учун илмоқ (LLM CEO матнли хулоса қўшади)."""
        return rep

    def final_report(self, parent_id):
        return self._finish(self.report(parent_id))

    def run_adhoc(self, title, task_type, owner, reviewer, dept, inp, success=None, outward=None):
        t = self._mk(None, title, task_type, owner, reviewer, dept, inp, success or {}, outward=outward,
                     due_at=core.iso(core.now() + datetime.timedelta(days=1)))
        self.run_task(t["task_id"])
        return self.store.get_task(t["task_id"])

    # ------------------------------------------------------------ вазифани бажариш цикли
    def run_task(self, tid):
        t = self.store.get_task(tid)
        if t["status"] == "Planned":
            self._tr(t, "Assigned")
        note = ""
        while True:
            t = self.store.get_task(tid)
            if t["attempts"] >= t["max_attempts"]:
                self._escalate(t, "уринишлар лимити тугади")
                break
            t["attempts"] += 1
            self.store.save_task(t)
            self._tr(t, "In_Progress", t["owner_agent"])
            resp = self._send("task_assign", t["owner_agent"], t, {
                "instruction": t["title"] + note, "input": t["input"],
                "success_criteria": t["success_criteria"], "attempt": t["attempts"]})
            outcome, note = self._handle_response(self.store.get_task(tid), resp)
            if outcome != "retry":
                break
        return self.store.get_task(tid)["status"]

    def _escalate(self, t, why):
        t = self.store.get_task(t["task_id"])
        t["block_reason"] = "escalated: " + why
        self.store.save_task(t)
        self._tr(t, "Escalated", note=why)
        self._send("clarification_request", "human", t, {
            "questions": ["%s: автоматик қайта уриниш тугади (%s). Қандай давом этамиз?" % (t["task_id"], why)],
            "reason": "escalation"})

    def _handle_response(self, t, resp):
        rtype, p = resp["type"], resp["payload"]
        owner = t["owner_agent"]

        if rtype == "task_result":
            t["output"], t["assumptions"], t["sources"] = p["output"], p["assumptions"], p["sources"]
            t["confidence"], t["open_questions"] = p["confidence"], p["open_questions"]
            self.store.save_task(t)
            self._tr(t, "Submitted", owner)
            self._tr(t, "In_Review")
            return self._review(self.store.get_task(t["task_id"]))

        if rtype == "clarification_request":
            t["block_reason"], t["open_questions"] = p["reason"], p["questions"]
            self.store.save_task(t)
            self._tr(t, "Blocked", note="агент савол берди: " + p["reason"])
            self._send("clarification_request", "human", self.store.get_task(t["task_id"]),
                       {"questions": p["questions"], "reason": p["reason"]})
            if p["reason"] == "kb_conflict":
                self._propose_kb_fix(self.store.get_task(t["task_id"]), p)
            return "stop", ""

        if rtype == "error_report":
            cat, desc = p["category"], p["description"]
            if p.get("needs_approval"):
                na = p["needs_approval"]
                eid = self.store.log_error("policy_violation", "ўрта", t["task_id"], owner, desc,
                                           "рухсатсиз кириш блокланди, инсон тасдиғи сўралди")
                t["error_ref"] = eid
                t["approval_required"] = True
                t["approval_reason"] = self.gate.rule(na["action_type"])["reason"]
                self.store.save_task(t)
                self._tr(t, "Awaiting_Approval", note="шахсий маълумотга кириш тасдиғи")
                ap = self.gate.create_approval([t["task_id"]], na["action_type"], na["content"], na["summary"])
                t = self.store.get_task(t["task_id"])
                t["approval_id"], t["approval_state"] = ap["approval_id"], "pending"
                self.store.save_task(t)
                self._send("approval_request", "human", t, {
                    "approval_id": ap["approval_id"], "action_type": na["action_type"], "summary": na["summary"]})
                return "stop", ""
            can_retry = (cat in ("agent_failure", "policy_violation", "timeout")
                         and t["attempts"] < t["max_attempts"])
            eid = self.store.log_error(cat, "ўрта", t["task_id"], owner, desc,
                                       "қайта уриниш" if can_retry else
                                       ("блокланди" if cat in ("tool_failure", "bad_input") else "эскалация"))
            t["error_ref"] = eid
            self.store.save_task(t)
            self._tr(t, "Failed", owner, note=cat)
            t = self.store.get_task(t["task_id"])
            if cat == "tool_failure":
                t["block_reason"] = "tool_failure"
                self.store.save_task(t)
                self._tr(t, "Blocked", note="инструмент ишламаяпти")
                self._send("clarification_request", "human", self.store.get_task(t["task_id"]), {
                    "questions": ["Инструмент ишламаяпти: %s. Тузатилгунча бу вазифа тўхтатилди. Инструментсиз давом этайми?" % desc],
                    "reason": "tool_failure"})
                return "stop", ""
            if cat == "bad_input":
                t["block_reason"] = "bad_input"
                self.store.save_task(t)
                self._tr(t, "Blocked", note="кирувчи маълумот яроқсиз")
                self._send("clarification_request", "human", self.store.get_task(t["task_id"]), {
                    "questions": ["Кирувчи маълумот яроқсиз: %s" % desc], "reason": "bad_input"})
                return "stop", ""
            if can_retry:
                self._tr(t, "Assigned", note="қайта уриниш")
                return "retry", " | Қайта уриниш: аниқроқ бажаринг"
            self._escalate(t, "агент хатоси (%s)" % desc)
            return "stop", ""

        return "stop", ""

    # ------------------------------------------------------------ текширув
    def _review(self, t):
        resp = self._send("review_request", t["reviewer"], t, {
            "output": t["output"], "success_criteria": t["success_criteria"],
            "sources": t["sources"], "task_type": t["task_type"]})
        if resp["type"] != "review_verdict":
            eid = self.store.log_error("agent_failure", "ўрта", t["task_id"], t["reviewer"],
                                       "Текширувчи нотўғри жавоб қайтарди", "вазифа блокланди")
            t["error_ref"], t["block_reason"] = eid, "reviewer_failure"
            self.store.save_task(t)
            self._tr(t, "Blocked")
            return "stop", ""
        v = resp["payload"]
        t["review_verdict"], t["review_notes"] = v["verdict"], v["notes"]
        self.store.save_task(t)
        t = self.store.get_task(t["task_id"])
        if v["verdict"] == "accept":
            self._tr(t, "Accepted", t["reviewer"])
            t = self.store.get_task(t["task_id"])
            if t["approval_required"]:
                t["approval_state"] = "queued"
                self.store.save_task(t)
                self._tr(t, "Awaiting_Approval", note="тасдиқ навбатда")
            else:
                self._tr(t, "Done")
            return "done", ""
        if v["verdict"] == "revise":
            self._tr(t, "Revision_Requested", t["reviewer"])
            t = self.store.get_task(t["task_id"])
            if t["attempts"] < t["max_attempts"]:
                return "retry", " | Қайта ишлаш: " + v["notes"]
            self._escalate(t, "текширув қайта ишлашни талаб қилди: " + v["notes"])
            return "stop", ""
        # reject
        self.store.log_error("policy_violation", "юқори", t["task_id"], t["owner_agent"],
                             "Текширув рад этди: " + v["notes"], "вазифа ёпилди")
        self._tr(t, "Rejected", t["reviewer"])
        self._tr(self.store.get_task(t["task_id"]), "Closed")
        return "stop", ""

    # ------------------------------------------------------------ билим базаси таклифи
    def _propose_kb_fix(self, t, p):
        content = {"kb_ids": p.get("conflicting_kb_ids", []), "change": "зиддиятни ҳал қилиш: биттасини архивлаш"}
        ap = self.gate.create_approval([t["task_id"]], "kb_modify", content,
                                       "Билим базаси зиддияти: ёзувлардан бирини архивлаш таклифи")
        self._send("kb_change_proposal", "human", t, {
            "kb_id": ",".join(p.get("conflicting_kb_ids", [])),
            "change": content["change"], "reason": p["reason"], "approval_id": ap["approval_id"]})

    # ------------------------------------------------------------ тасдиқ сўровлари
    def _items_for(self, t):
        out = t["output"] or {}
        if t["task_type"] == "draft_content_plan":
            return [{"task_id": t["task_id"], "post_id": p["post_id"], "channel": p["channel"], "text": p["text"]}
                    for p in out.get("posts", [])]
        if t["task_type"] == "draft_followup":
            return [{"task_id": t["task_id"], "lead_id": m["lead_id"], "channel": m["channel"], "text": m["text"]}
                    for m in out.get("messages", [])]
        return []

    def _open_approvals(self, parent_id):
        kids = [t for t in self.store.all_tasks() if t["parent_task_id"] == parent_id]
        queued = [t for t in kids if t["status"] == "Awaiting_Approval" and t["approval_state"] == "queued"]
        groups = {}
        for t in queued:
            groups.setdefault(t["outward_action"], []).append(t)
        for action, ts in groups.items():
            items = []
            for t in ts:
                items += self._items_for(t)
            summary = "%s: %d та элемент (%s)" % (self.gate.rule(action)["reason"], len(items),
                                                  ", ".join(t["task_id"] for t in ts))
            ap = self.gate.create_approval([t["task_id"] for t in ts], action, items, summary)
            for t in ts:
                t = self.store.get_task(t["task_id"])
                t["approval_id"], t["approval_state"] = ap["approval_id"], "pending"
                self.store.save_task(t)
            self._send("approval_request", "human", self.store.get_task(ts[0]["task_id"]), {
                "approval_id": ap["approval_id"], "action_type": action, "summary": summary})

    def apply_decision(self, approval_id):
        ap = self.gate.get_approval(approval_id)
        parents = set()
        for tid in ap["task_ids"]:
            t = self.store.get_task(tid)
            if t["parent_task_id"]:
                parents.add(t["parent_task_id"])
            if ap["state"] == "approved":
                t["approval_state"], t["approver"], t["decided_at"] = "approved", ap["decided_by"], ap["decided_at"]
                self.store.save_task(t)
                if t["status"] == "Awaiting_Approval":
                    self._tr(t, "Approved", "human")
            elif ap["state"] == "declined":
                t["approval_state"], t["approver"], t["decided_at"] = "declined", ap["decided_by"], ap["decided_at"]
                self.store.save_task(t)
                self._tr(t, "Declined", "human")
                self._tr(self.store.get_task(tid), "Closed")
        for pid in parents:
            self.finalize_parent(pid)

    def execute_release(self, approval_id):
        """Тасдиқланган мазмунни СИМУЛЯЦИЯ қилинган чиқиш қутисига чиқаради."""
        ap = self.gate.get_approval(approval_id)
        tasks = [self.store.get_task(i) for i in ap["task_ids"]]
        items = []
        for t in tasks:
            items += self._items_for(t)
        try:
            entries = self.gate.execute(approval_id, ap["action_type"], items)
        except core.PolicyViolation as e:
            self.store.log_error("policy_violation", "юқори", ap["task_ids"][0], self.name,
                                 "Чиқаришга уриниш блокланди (%s): %s" % (e.code, e),
                                 "чиқариш бўлмади")
            res = {"released": False, "reason": e.code}
            if e.code == "content_changed":
                new = self.gate.create_approval(ap["task_ids"], ap["action_type"], items,
                                                ap["summary"] + " [қайта тасдиқ: матн ўзгарган]")
                for t in tasks:
                    t = self.store.get_task(t["task_id"])
                    t["approval_id"], t["approval_state"] = new["approval_id"], "pending"
                    self.store.save_task(t)
                    if t["status"] == "Approved":
                        self._tr(t, "Awaiting_Approval", note="қайта тасдиқ")
                self._send("approval_request", "human", self.store.get_task(ap["task_ids"][0]), {
                    "approval_id": new["approval_id"], "action_type": ap["action_type"],
                    "summary": new["summary"]})
                res["new_approval_id"] = new["approval_id"]
            return res
        parents = set()
        for tid in ap["task_ids"]:
            t = self.store.get_task(tid)
            if t["parent_task_id"]:
                parents.add(t["parent_task_id"])
            self._tr(t, "Done", note="тасдиқланган, СИМУЛЯЦИЯ қилинган чиқариш")
        for pid in parents:
            self.finalize_parent(pid)
        return {"released": True, "outbox": entries}

    # ------------------------------------------------------------ умумий вазифа ҳолати
    def finalize_parent(self, parent_id):
        p = self.store.get_task(parent_id)
        if p["status"] != "In_Progress" and p["status"] != "Blocked":
            return p
        kids = [t for t in self.store.all_tasks() if t["parent_task_id"] == parent_id]
        st = [t["status"] for t in kids]
        if st and all(s in core.TERMINAL for s in st):
            if all(s == "Done" for s in st) and p["status"] == "In_Progress":
                return self._tr(p, "Done", note="барча қисмлар тугади")
            if "Closed" in st and p["status"] == "In_Progress":
                return self._tr(p, "Closed", note="баъзи қисмлар ёпилган")
            return p
        if any(s in ("Blocked", "Escalated", "Failed") for s in st) and p["status"] == "In_Progress":
            p["block_reason"] = "child_blocked"
            self.store.save_task(p)
            return self._tr(p, "Blocked", note="қисм вазифа тўхтаган")
        return p

    # ------------------------------------------------------------ ҳисобот
    def report(self, parent_id, status=None):
        p = self.store.get_task(parent_id)
        kids = [t for t in self.store.all_tasks() if t["parent_task_id"] == parent_id]
        ids = {parent_id} | {t["task_id"] for t in kids}
        errs = [e for e in self.store.read_log("errors") if e["task_id"] in ids]
        pending = sorted({t["approval_id"] for t in kids
                          if t["status"] == "Awaiting_Approval" and t["approval_id"]})
        needs = []
        for t in [p] + kids:
            if t["status"] in ("Blocked", "Escalated"):
                needs.append({"task_id": t["task_id"], "reason": t["block_reason"],
                              "questions": t["open_questions"]})
        return {
            "banner": BANNER, "parent_task_id": parent_id, "status": status or p["status"],
            "parent_status": p["status"],
            "tasks": [{"task_id": t["task_id"], "type": t["task_type"], "owner": t["owner_agent"],
                       "status": t["status"], "attempts": t["attempts"], "approval_id": t["approval_id"]}
                      for t in kids],
            "pending_approvals": pending, "needs_human": needs, "error_count": len(errs),
        }
