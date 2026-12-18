# -*- coding: utf-8 -*-
"""Агентлар (ТЕСТ режими): детерминистик СИМУЛЯЦИЯ. Улар LLM эмас, қоидага асосланган "ҳаракатлантирувчилар".

Мақсад: маълумот оқими, статуслар, текширув ва тасдиқ қоидаларини синаш.
Агент ҳеч қачон: тасдиқ бермайди, ташқарига чиқармайди, статусни ўзи 'Accepted' қилмайди.
"""
import re

from . import core
from .core import BANNER

PHONE_RE = re.compile(r"\+?998[\s\-()]*\d{2}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PRICE_RE = re.compile(r"\d[\d\s]*\d\s*(?:сўм|сум|so'm|UZS)", re.I)
PERCENT_RE = re.compile(r"\d+\s*%")
LEADS_SOURCE = "test_data/leads.json"


def score_lead(pv):
    s = pv["interest_level"] * 2
    reasons = ["қизиқиш %d×2" % pv["interest_level"]]
    if pv["budget_ok"]:
        s += 3
        reasons.append("бюджет мос +3")
    if pv["ready_in_days"] <= 14:
        s += 2
        reasons.append("14 кун ичида тайёр +2")
    return s, reasons


def segment_of(score):
    return "hot" if score >= 8 else ("warm" if score >= 5 else "cold")


def contains_pii(text):
    return bool(PHONE_RE.search(text) or EMAIL_RE.search(text))


class Ctx:
    def __init__(self, store, kb, vault, tools):
        self.store, self.kb, self.vault, self.tools = store, kb, vault, tools


class Agent:
    name = ""
    department = ""

    def __init__(self, ctx):
        self.ctx = ctx
        self.chaos = {}   # тест учун сохта носозлик флаглари
        self.calls = 0

    def _crash_if_needed(self):
        if self.chaos.get("crash", 0) > 0:
            self.chaos["crash"] -= 1
            raise core.AgentError("TEST: сохта агент ишдан чиқиши")

    def _bad(self, desc):
        return "error_report", {"category": "bad_input", "description": desc}


# ====================================================================== Marketing: Контент
class ContentAgent(Agent):
    name = "marketing_content"
    department = "Marketing"

    def handle(self, msg):
        self.calls += 1
        if msg["type"] != "task_assign":
            return self._bad("Контент агенти фақат task_assign қабул қилади")
        self._crash_if_needed()
        inp = msg["payload"]["input"]
        tid = msg["task_id"]
        if inp.get("type") != "draft_content_plan":
            return self._bad("Номаълум вазифа тури: %s" % inp.get("type"))
        kb = self.ctx.kb
        try:
            course = kb.get(inp["course_kb_id"])
            kb.get("KB-BRAND-VOICE")
            kb.get("KB-FORBIDDEN-PROMISES")
        except core.KBError as e:
            return self._bad(str(e))
        sources = [course["kb_id"], "KB-BRAND-VOICE", "KB-FORBIDDEN-PROMISES"]

        price = None
        if inp.get("include_price"):
            prices = kb.prices_for(course["kb_id"])
            vals = sorted({p["data"]["amount_text"] for p in prices})
            if len(vals) > 1:
                return "clarification_request", {
                    "reason": "kb_conflict",
                    "questions": ["%s учун нархнинг %d та тасдиқланган версияси бор: %s. Қайси бири тўғри?"
                                  % (course["title"], len(vals), " / ".join(vals))],
                    "conflicting_kb_ids": [p["kb_id"] for p in prices],
                }
            if not vals:
                return "clarification_request", {
                    "reason": "no_price",
                    "questions": ["%s учун тасдиқланган нарх билим базасида йўқ. Нархсиз ёзайми?" % course["title"]],
                }
            price = vals[0]
            sources.append(prices[0]["kb_id"])

        trends = []
        if inp.get("use_trends"):
            try:
                trends = self.ctx.tools.call("trend_lookup", self.name, tid, course["title"])
            except core.ToolUnavailable as e:
                return "error_report", {"category": "tool_failure",
                                        "description": "trend_lookup ишламаяпти: %s" % e}

        d = course["data"]
        title = course["title"]
        banner_on = self.chaos.get("omit_banner", 0) <= 0
        if not banner_on:
            self.chaos["omit_banner"] -= 1
        head = (BANNER + "\n\n") if banner_on else ""

        p1 = "%s%s\n%s.\nДавомийлиги: %s. Кимлар учун: %s.\nБатафсил маълумот учун DM'га ёзинг." % (
            head, title, d["description"], d["duration"], d["audience"])
        p2 = "%s%s Бизнесни режалаштиришда қаерда тўхтаб қоляпсиз? Курс шу саволларга амалий жавоб беради." % (
            BANNER + "\n\n", title)
        if trends:
            p2 += "\nМавзу ғояси: %s" % trends[0]
        p3 = "%s%s учун ариза қабули давом этяпти." % (BANNER + "\n\n", title)
        if price:
            p3 += "\nНарх: %s." % price
        p3 += "\nАриза қолдириш: [ТЕСТ-ҲАВОЛА]"
        if self.chaos.get("leak_pii", 0) > 0:
            self.chaos["leak_pii"] -= 1
            p2 += "\nАлоқа: +998 00 000 00 01"

        days = int(inp.get("deadline_days", 14))
        posts = [
            {"post_id": "P1", "channel": core.CH_IG, "day": 1, "text": p1},
            {"post_id": "P2", "channel": core.CH_IG, "day": max(2, days // 3), "text": p2},
            {"post_id": "P3", "channel": core.CH_TG, "day": max(3, (2 * days) // 3), "text": p3},
        ]
        n = int(inp.get("target", 0))
        output = {"banner": BANNER if banner_on else None, "posts": posts,
                  "target_applications": n, "price_included": bool(price), "trends": list(trends)}
        assumptions = [
            "TEST фараз: %d та ариза учун тахминан %d та қизиқувчи керак (10%% конверсия фарази, ҳақиқий эмас)" % (n, n * 10),
            "Постлар фақат қоралама: чиқариш инсон тасдиғисиз мумкин эмас",
        ]
        open_q = [] if price else ["Нарх постларда кўрсатилмади (топшириқда нарх сўралмаган)"]
        return "task_result", {"output": output, "assumptions": assumptions, "sources": sources,
                               "confidence": "юқори" if trends else "ўрта", "open_questions": open_q}


# ====================================================================== Sales: Квалификация
class QualificationAgent(Agent):
    name = "sales_qualification"
    department = "Sales"

    def handle(self, msg):
        self.calls += 1
        if msg["type"] != "task_assign":
            return self._bad("Квалификация агенти фақат task_assign қабул қилади")
        self._crash_if_needed()
        inp = msg["payload"]["input"]
        typ = inp.get("type")
        vault = self.ctx.vault

        if typ == "qualify_leads":
            if not vault.list_ids():
                return "clarification_request", {
                    "reason": "no_leads",
                    "questions": ["Лидлар манбаси бўш. Лидлар файлини тўлдирингми ёки лидларсиз давом этайми?"]}
            scored = []
            for lid in vault.list_ids():
                pv = vault.public_view(lid)
                s, why = score_lead(pv)
                scored.append({"lead_id": lid, "score": s, "segment": segment_of(s), "reasons": why})
            scored.sort(key=lambda x: (-x["score"], x["lead_id"]))
            counts = {k: sum(1 for x in scored if x["segment"] == k) for k in ("hot", "warm", "cold")}
            return "task_result", {
                "output": {"banner": BANNER, "scored": scored, "counts": counts},
                "assumptions": ["Балл формуласи: қизиқиш×2 + бюджет мос(+3) + 14 кунда тайёр(+2); hot≥8, warm≥5",
                                "Алоқа маълумотига кирилмади (тасдиқсиз мумкин эмас)"],
                "sources": [LEADS_SOURCE], "confidence": "юқори",
                "open_questions": [],
            }

        if typ == "draft_followup":
            try:
                course = self.ctx.kb.get(inp["course_kb_id"])
                self.ctx.kb.get("KB-BRAND-VOICE")
                self.ctx.kb.get("KB-FORBIDDEN-PROMISES")
            except core.KBError as e:
                return self._bad(str(e))
            msgs = []
            for x in inp.get("scored", []):
                if x["segment"] not in ("hot", "warm"):
                    continue
                if x["segment"] == "hot":
                    body = ("Ассалому алайкум, {ИСМ}! %s бўйича қизиқишингиз учун раҳмат. "
                            "Сизга қулай вақтда қисқа суҳбат ўтказсак бўладими?" % course["title"])
                else:
                    body = ("Ассалому алайкум, {ИСМ}! %s ҳақида қўшимча маълумот юборсам бўладими?"
                            % course["title"])
                msgs.append({"lead_id": x["lead_id"], "segment": x["segment"],
                             "channel": core.CH_TG, "text": BANNER + "\n\n" + body})
            return "task_result", {
                "output": {"banner": BANNER, "messages": msgs},
                "assumptions": ["Исм ўрнида {ИСМ} жой тутувчи: алоқа маълумотига кирилмаган",
                                "Хабарлар қоралама: юбориш инсон тасдиғисиз мумкин эмас"],
                "sources": [course["kb_id"], "KB-BRAND-VOICE", "KB-FORBIDDEN-PROMISES", LEADS_SOURCE],
                "confidence": "ўрта", "open_questions": [],
            }

        if typ == "get_contact":
            fields = inp.get("fields", ["phone"])
            try:
                vault.get_contact(inp["lead_id"], fields, inp.get("purpose", ""), inp.get("approval_id"))
            except core.PolicyViolation as e:
                if e.code == "approval_required":
                    return "error_report", {
                        "category": "policy_violation", "description": str(e),
                        "needs_approval": {
                            "action_type": "access_pii",
                            "content": {"lead_id": inp["lead_id"], "fields": sorted(fields),
                                        "purpose": inp.get("purpose", "")},
                            "summary": "Лид %s алоқа маълумотларига (%s) кириш" % (inp["lead_id"], ", ".join(fields)),
                        }}
                return "error_report", {"category": "policy_violation", "description": "%s (%s)" % (e, e.code)}
            return "task_result", {"output": {"fields_returned": sorted(fields), "note": "қийматлар журналга ёзилмайди"},
                                   "assumptions": [], "sources": [LEADS_SOURCE], "confidence": "юқори",
                                   "open_questions": []}
        return self._bad("Номаълум вазифа тури: %s" % typ)


# ====================================================================== Текширувчилар
class Reviewer(Agent):
    def _forbidden(self, texts):
        phrases = self.ctx.kb.get("KB-FORBIDDEN-PROMISES")["data"]["phrases"]
        hits = []
        for t in texts:
            low = t.lower()
            hits += [p for p in phrases if p in low]
        return hits

    def _sources_ok(self, sources, extra_ok=()):
        bad = []
        if not sources:
            return ["sources бўш"]
        for s in sources:
            if s in extra_ok:
                continue
            try:
                self.ctx.kb.get(s)
            except core.KBError:
                bad.append(s)
        return bad

    def _claims_issues(self, texts, price_included):
        """Нарх ва чегирма ваъдалари: тасдиқланмаган нарх ёки фоиз ваъдаси матнда бўлмаслиги керак."""
        issues = []
        low = " ".join(texts).lower()
        if PERCENT_RE.search(low) or "чегирма" in low or "скидка" in low:
            issues.append("чегирма/фоиз ваъдаси бор (нарх ўзгартириш инсон тасдиғини талаб қилади)")
        approved = " ".join(e["data"]["amount_text"] for e in self.ctx.kb.usable("price")).replace(" ", "")
        for t in texts:
            for m in PRICE_RE.findall(t):
                if not price_included:
                    issues.append("нарх сўралмаган, лекин матнда нарх бор: %r" % m.strip())
                elif m.replace(" ", "") not in approved:
                    issues.append("тасдиқланмаган нарх матнда: %r" % m.strip())
        return issues

    @staticmethod
    def _verdict(issues, fatal):
        if fatal:
            return "review_verdict", {"verdict": "reject", "notes": "; ".join(issues), "issues": issues}
        if issues:
            return "review_verdict", {"verdict": "revise", "notes": "; ".join(issues), "issues": issues}
        return "review_verdict", {"verdict": "accept", "notes": "Барча текширувлар ўтди", "issues": []}


class MarketingHead(Reviewer):
    name = "marketing_head"
    department = "Marketing"

    def handle(self, msg):
        self.calls += 1
        p = msg["payload"]
        out = p["output"] or {}
        posts = out.get("posts", [])
        texts = [x["text"] for x in posts]
        issues, fatal = [], False
        if out.get("banner") != BANNER or any(not t.startswith(BANNER) for t in texts):
            issues.append("ТЕСТ белгиси (banner) етишмайди")
        bad = self._sources_ok(p["sources"])
        if bad:
            issues.append("яроқсиз манба: %s" % bad)
        hits = self._forbidden(texts)
        if hits:
            issues.append("тақиқланган ваъда: %s" % hits)
        if any(contains_pii(t) for t in texts):
            issues.append("матнда шахсий маълумот бор")
            fatal = True
        issues += self._claims_issues(texts, bool(out.get("price_included")))
        need = int(p["success_criteria"].get("min_posts", 1))
        if len(posts) < need:
            issues.append("постлар сони етарли эмас (%d<%d)" % (len(posts), need))
        return self._verdict(issues, fatal)


class SalesHead(Reviewer):
    name = "sales_head"
    department = "Sales"

    def handle(self, msg):
        self.calls += 1
        p = msg["payload"]
        out = p["output"] or {}
        vault = self.ctx.vault
        issues, fatal = [], False
        if out.get("banner") != BANNER:
            issues.append("ТЕСТ белгиси (banner) етишмайди")
        bad = self._sources_ok(p["sources"], extra_ok=(LEADS_SOURCE,))
        if bad:
            issues.append("яроқсиз манба: %s" % bad)
        if p["task_type"] == "qualify_leads":
            truth = {}
            for lid in vault.list_ids():
                s, _ = score_lead(vault.public_view(lid))
                truth[lid] = (s, segment_of(s))
            got = {x["lead_id"]: (x["score"], x["segment"]) for x in out.get("scored", [])}
            if got != truth:
                diff = sorted(l for l in truth if got.get(l) != truth[l])
                issues.append("балллар қайта ҳисобдан фарқ қилади: %s (тўғриси: %s)" % (
                    diff, {l: truth[l][0] for l in diff}))
        elif p["task_type"] == "draft_followup":
            msgs = out.get("messages", [])
            texts = [m["text"] for m in msgs]
            for m in msgs:
                s, seg = score_lead(vault.public_view(m["lead_id"])), None
                seg = segment_of(s[0])
                if seg not in ("hot", "warm"):
                    issues.append("%s: сегмент %s, хабар керак эмас" % (m["lead_id"], seg))
                if not m["text"].startswith(BANNER):
                    issues.append("%s: ТЕСТ белгиси йўқ" % m["lead_id"])
            if self._forbidden(texts):
                issues.append("тақиқланган ваъда топилди")
            issues += self._claims_issues(texts, False)
            if any(contains_pii(t) for t in texts):
                issues.append("матнда шахсий маълумот бор")
                fatal = True
            if len(msgs) < int(p["success_criteria"].get("min_messages", 1)):
                issues.append("хабарлар сони етарли эмас")
        return self._verdict(issues, fatal)
