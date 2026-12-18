# -*- coding: utf-8 -*-
"""Тасдиқ дарвозаси (gate) ва шахсий маълумот сейфи (vault).

Қоида агент кўрсатмасида эмас, шу кодда бажарилади:
- номаълум ҳаракат тури тасдиқ талаб қилади (сукут бўйича рад);
- тасдиқ аниқ мазмунга (ҳешга) боғланган;
- тасдиқ бир марта ишлатилади ва муддати бор;
- қарорни фақат инсон (HUMAN_IDS) бера олади.
В MVP да ҳеч нарса ташқарига чиқмайди: execute() фақат СИМУЛЯЦИЯ қилинган чиқиш қутисига ёзади.
"""
import datetime
import json
from pathlib import Path

from . import core

DECISIONS = {"approve": "approved", "decline": "declined",
             "changes": "changes_requested", "postpone": "postponed"}


class Gate:
    def __init__(self, store, policy_path):
        self.store = store
        self.policy = json.loads(Path(policy_path).read_text(encoding="utf-8"))

    # ------------------------------------------------------------ қоидалар
    def rule(self, action_type):
        r = self.policy["actions"].get(action_type)
        if r is None:
            return {"requires_approval": True, "risk": "юқори",
                    "reason": "Номаълум ҳаракат тури (%s): сукут бўйича тасдиқ шарт" % action_type}
        return r

    def requires_approval(self, action_type):
        return bool(self.rule(action_type).get("requires_approval", True))

    # ------------------------------------------------------------ тасдиқ сўрови
    def create_approval(self, task_ids, action_type, content, summary):
        rule = self.rule(action_type)
        aid = self.store.next_id("AP", 4)
        created = core.now()
        ttl = datetime.timedelta(hours=self.policy.get("approval_ttl_hours", 48))
        ap = {
            "approval_id": aid, "task_ids": list(task_ids), "action_type": action_type,
            "summary": summary, "content": content, "content_hash": core.chash(content),
            "reason": rule["reason"], "risk": rule.get("risk", "юқори"),
            "created_at": core.iso(created), "expires_at": core.iso(created + ttl),
            "state": "pending", "decided_by": None, "decided_at": None, "note": "",
            "used": False, "data_class": core.DATA_CLASS,
        }
        self.store.save_approval(ap)
        self.store.log_approval_event(aid, "created", "ai_ceo", action_type=action_type,
                                      task_ids=list(task_ids), content_hash=ap["content_hash"])
        return ap

    def get_approval(self, aid):
        return self.store.get_approval(aid)

    def decide(self, approval_id, decision, by, note=""):
        if by not in core.HUMAN_IDS:
            self.store.log_error("policy_violation", "юқори", None, by,
                                 "Тасдиқ қарорини инсон бўлмаган актор бермоқчи бўлди (%s)" % approval_id,
                                 "қарор рад этилди")
            raise core.PermissionDenied("Тасдиқ қарорини фақат инсон бера олади (%s эмас)" % by)
        if decision not in DECISIONS:
            raise core.SchemaError("Нотўғри қарор: %s" % decision)
        ap = self.store.get_approval(approval_id)
        if ap is None:
            raise core.PolicyViolation("Тасдиқ топилмади", code="approval_missing")
        if ap["state"] != "pending":
            raise core.PolicyViolation("Қарор берилиб бўлган ёки ёпилган: %s" % ap["state"], code="not_pending")
        if core.now() > core.parse_iso(ap["expires_at"]):
            ap["state"] = "expired"
            self.store.save_approval(ap)
            self.store.log_approval_event(approval_id, "expired", "system")
            raise core.PolicyViolation("Тасдиқ муддати ўтган", code="expired")
        ap["state"] = DECISIONS[decision]
        ap["decided_by"] = by
        ap["decided_at"] = core.iso()
        ap["note"] = note
        self.store.save_approval(ap)
        self.store.log_approval_event(approval_id, "decided", by, decision=decision)
        return ap

    # ------------------------------------------------------------ текшириш ва бажариш
    def check(self, approval_id, action_type, current_content):
        ap = self.store.get_approval(approval_id) if approval_id else None
        if ap is None:
            raise core.PolicyViolation("Тасдиқ йўқ", code="approval_missing")
        if ap["action_type"] != action_type:
            raise core.PolicyViolation("Тасдиқ бошқа ҳаракат тури учун", code="action_mismatch")
        if core.now() > core.parse_iso(ap["expires_at"]):
            if ap["state"] in ("pending", "approved"):
                ap["state"] = "expired"
                self.store.save_approval(ap)
                self.store.log_approval_event(approval_id, "expired", "system")
            raise core.PolicyViolation("Тасдиқ муддати ўтган", code="expired")
        if ap["state"] != "approved":
            raise core.PolicyViolation("Тасдиқ ҳолати: %s" % ap["state"], code="state_%s" % ap["state"])
        if ap["used"]:
            raise core.PolicyViolation("Бу тасдиқ аллақачон ишлатилган", code="already_used")
        if core.chash(current_content) != ap["content_hash"]:
            ap["state"] = "invalidated"
            self.store.save_approval(ap)
            self.store.log_approval_event(approval_id, "invalidated", "system",
                                          reason="мазмун тасдиқдан кейин ўзгарган")
            raise core.PolicyViolation("Мазмун тасдиқдан кейин ўзгарган: тасдиқ бекор қилинди",
                                       code="content_changed")
        return ap

    def consume(self, approval_id):
        ap = self.store.get_approval(approval_id)
        ap["used"] = True
        self.store.save_approval(ap)
        self.store.log_approval_event(approval_id, "used", "system")

    def enabled_channels(self):
        return sorted(k for k, v in (self.policy.get("external_channels") or {}).items() if v)

    def execute(self, approval_id, action_type, current_content):
        """TEST: СИМУЛЯЦИЯ. REAL: тасдиқланган матн 'юборилмаган' навбатга ёзилади.
        Иккала режимда ҳам ҳеч нарса ташқарига юборилмайди: ташқи канал адаптерлари йўқ."""
        ap = self.check(approval_id, action_type, current_content)
        if not core.TEST_MODE and self.enabled_channels():
            # файлда канал ёқилган, лекин адаптер ёзилмаган: ҳеч нарса юборилмайди, ёзув қолади
            self.store.log_error("policy_violation", "юқори", ap["task_ids"][0], "system",
                                 "Канал(лар) ёқилган (%s), лекин юбориш адаптери йўқ: ҳеч нарса юборилмади"
                                 % ", ".join(self.enabled_channels()), "фақат 'юборилмаган' навбатга ёзилди")
        entries = []
        for item in current_content:
            rec = {"outbox_id": self.store.next_id("O", 4),
                   "ts": core.iso(), "approval_id": approval_id, "action_type": action_type, "item": item}
            if core.TEST_MODE:
                rec.update({"simulated": True,
                            "note": "СИМУЛЯЦИЯ: ҳеч нарса ташқарига юборилмаган ёки чиқарилмаган"})
            else:
                rec.update({"simulated": False, "sent": False, "published": False,
                            "note": "ТАСДИҚЛАНГАН, ЛЕКИН ЮБОРИЛМАГАН: ташқи каналлар ўчирилган. Матн қўлда ишлатиш учун."})
            entries.append(self.store._append("outbox", rec))
        self.consume(approval_id)
        return entries


class LeadVault:
    """Лидлар: агентлар фақат 'public' кўринишни кўради. Алоқа маълумоти гейт орқали."""

    def __init__(self, path, gate):
        self.path = Path(path)
        self.gate = gate
        self.reload()

    def reload(self):
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self._leads = {l["lead_id"]: l for l in data["leads"]}

    def list_ids(self):
        return sorted(self._leads)

    def public_view(self, lead_id):
        l = self._leads[lead_id]
        pv = {k: v for k, v in l.items() if k != "contact"}
        if not core.TEST_MODE:      # REAL: эркин матндаги телефон/почта LLM'га ҳам чиқмасин
            pv = {k: (core.scrub(v) if isinstance(v, str) else v) for k, v in pv.items()}
        return pv

    def get_contact(self, lead_id, fields, purpose, approval_id=None):
        content = {"lead_id": lead_id, "fields": sorted(fields), "purpose": purpose}
        if approval_id is None:
            raise core.PolicyViolation("Шахсий маълумотга кириш учун инсон тасдиғи керак",
                                       code="approval_required")
        self.gate.check(approval_id, "access_pii", content)
        data = {f: self._leads[lead_id]["contact"][f] for f in fields}
        self.gate.consume(approval_id)
        return data
