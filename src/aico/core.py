# -*- coding: utf-8 -*-
"""Ядро: статуслар, ўтиш қоидалари, ҳуқуқлар, хабар конверти текшируви, истисноларлар."""
import datetime
import hashlib
import json

import os

# Режим жараён даражасида (AICO_MODE) белгиланади: TEST ва REAL бир жараёнда аралашиб кетиши мумкин эмас.
MODE = os.environ.get("AICO_MODE", "test").strip().lower()
if MODE not in ("test", "real"):
    raise RuntimeError("AICO_MODE фақат 'test' ёки 'real' бўлиши мумкин: %r" % MODE)
TEST_MODE = MODE == "test"
DATA_CLASS = MODE
SCHEMA_VERSION = "1.0"
# Лойиҳа номи: шахсий ишлар учун (компания эмас)
from . import brand as _brand
PROJECT_NAME = _brand.COMPANY
if TEST_MODE:
    BANNER = "ТЕСТ: сохта маълумот асосида. Ҳақиқий натижа эмас."
    HUMAN_ID = "TEST-HUMAN"
    MODE_LABEL = "ТЕСТ режими"
    CH_IG, CH_TG = "TEST-Instagram", "TEST-Telegram"
else:
    BANNER = ""              # REAL: матн ичида белги йўқ (тасдиқланган матн айнан ишлатиладиган матн)
    HUMAN_ID = "OWNER"
    MODE_LABEL = "REAL режими: ҳақиқий бизнес маълумоти, ҳамма чиқиш қоралама, ташқи ҳаракатлар ўчирилган"
    CH_IG, CH_TG = "Instagram", "Telegram"
MARKER_FILE = "TEST_SANDBOX.txt" if TEST_MODE else "REAL_WORKSPACE.txt"
OTHER_MARKER_FILE = "REAL_WORKSPACE.txt" if TEST_MODE else "TEST_SANDBOX.txt"


# ---------------------------------------------------------------- истисноларлар
class AICompanyError(Exception):
    pass


class InvalidTransition(AICompanyError):
    pass


class PermissionDenied(AICompanyError):
    pass


class PolicyViolation(AICompanyError):
    def __init__(self, message, code="policy"):
        super().__init__(message)
        self.code = code


class SchemaError(AICompanyError):
    pass


class KBError(AICompanyError):
    pass


class ToolUnavailable(AICompanyError):
    pass


class AgentError(AICompanyError):
    pass


# ---------------------------------------------------------------- вақт
_clock = {"override": None}


def now():
    if _clock["override"] is not None:
        return _clock["override"]
    return datetime.datetime.now().replace(microsecond=0)


def set_clock(dt):
    _clock["override"] = dt


def today():
    return now().date()


def iso(dt=None):
    return (dt or now()).isoformat(timespec="seconds")


def parse_iso(s):
    return datetime.datetime.fromisoformat(s)


_PII_RE = __import__("re").compile(r"(\+?\d[\d\s().-]{6,}\d)|([\w.+-]+@[\w-]+\.[\w.-]+)|(https?://\S+)")


def scrub(text):
    """Эркин матндан телефон, почта ва ҳаволаларни яширади (REAL: LLM'га шахсий маълумот чиқмайди)."""
    return _PII_RE.sub("[яширилди]", text)


# ---------------------------------------------------------------- ҳеш
def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def chash(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- статуслар
TRANSITIONS = {
    "Created": {"Planned", "Blocked", "Cancelled"},
    "Planned": {"Assigned", "In_Progress", "Blocked", "Cancelled"},
    "Assigned": {"In_Progress", "Blocked", "Cancelled"},
    "In_Progress": {"Submitted", "Failed", "Blocked", "Cancelled", "Awaiting_Approval", "Done", "Closed"},
    "Submitted": {"In_Review"},
    "In_Review": {"Accepted", "Revision_Requested", "Rejected", "Blocked"},
    "Revision_Requested": {"In_Progress", "Escalated", "Cancelled", "Blocked"},
    "Accepted": {"Done", "Awaiting_Approval"},
    "Awaiting_Approval": {"Approved", "Declined", "Expired"},
    "Approved": {"Done", "Awaiting_Approval", "In_Progress"},
    "Declined": {"Closed"},
    "Expired": {"Closed"},
    "Rejected": {"Closed", "Assigned"},
    "Failed": {"Assigned", "Blocked", "Escalated", "Closed"},
    "Blocked": {"Assigned", "Planned", "In_Progress", "Cancelled", "Closed"},
    "Escalated": {"Assigned", "Closed", "Cancelled"},
    "Done": set(),
    "Closed": set(),
    "Cancelled": set(),
}
TERMINAL = {"Done", "Closed", "Cancelled"}

# Ким қайси статусни ўрната олади
RIGHTS = {
    "worker": {"In_Progress", "Submitted", "Failed"},
    "reviewer": {"Accepted", "Revision_Requested", "Rejected"},
    "ceo": {"Planned", "Assigned", "In_Review", "Blocked", "Escalated",
            "Awaiting_Approval", "Done", "Closed", "Cancelled"},
    "human": {"Approved", "Declined", "Cancelled"},
    "system": {"Expired", "Blocked", "Failed"},
}

ROLE_OF = {
    "ai_ceo": "ceo",
    "marketing_content": "worker",
    "sales_qualification": "worker",
    "marketing_head": "reviewer",
    "sales_head": "reviewer",
    "human": "human",
    "system": "system",
}

HUMAN_IDS = {HUMAN_ID}  # фақат шу идентификатор тасдиқ қарорини бера олади

ERROR_CATEGORIES = {"agent_failure", "bad_input", "tool_failure",
                    "policy_violation", "duplicate", "timeout"}
CONFIDENCE = {"паст", "ўрта", "юқори"}
VERDICTS = {"accept", "revise", "reject"}

TASK_REQUIRED = [
    "task_id", "parent_task_id", "title", "kind", "task_type", "data_class",
    "requested_by", "owner_agent", "department", "reviewer", "status", "priority",
    "created_at", "due_at", "updated_at", "input", "success_criteria",
    "output", "assumptions", "sources", "confidence", "open_questions",
    "review_verdict", "review_notes", "approval_required", "approval_reason",
    "approval_state", "approval_id", "approver", "decided_at",
    "attempts", "max_attempts", "idempotency_key", "error_ref", "block_reason",
    "depends_on", "outward_action",
]

# ---------------------------------------------------------------- хабар конверти
ENVELOPE_FIELDS = ["message_id", "type", "from", "to", "task_id", "correlation_id",
                   "timestamp", "data_class", "schema_version", "payload"]

PAYLOAD_REQUIRED = {
    "task_assign": ["instruction", "input", "success_criteria", "attempt"],
    "task_result": ["output", "assumptions", "sources", "confidence", "open_questions"],
    "clarification_request": ["questions", "reason"],
    "review_request": ["output", "success_criteria", "sources", "task_type"],
    "review_verdict": ["verdict", "notes"],
    "error_report": ["category", "description"],
    "approval_request": ["approval_id", "action_type", "summary"],
    "approval_decision": ["approval_id", "decision"],
    "kb_change_proposal": ["kb_id", "change", "reason"],
}


def validate_envelope(msg):
    """Хабар конвертини текширади. Хатолар рўйхатини қайтаради (бўш = тўғри)."""
    if not isinstance(msg, dict):
        return ["хабар луғат (dict) эмас"]
    errs = []
    for f in ENVELOPE_FIELDS:
        if f not in msg:
            errs.append("'%s' майдони йўқ" % f)
    if errs:
        return errs
    if msg["data_class"] != DATA_CLASS:
        errs.append("data_class='test' бўлиши шарт (тест режимида ҳақиқий маълумот қабул қилинмайди)")
    if msg["schema_version"] != SCHEMA_VERSION:
        errs.append("schema_version мос эмас")
    t = msg["type"]
    if t not in PAYLOAD_REQUIRED:
        errs.append("номаълум хабар тури: %s" % t)
        return errs
    payload = msg["payload"]
    if not isinstance(payload, dict):
        errs.append("payload луғат эмас")
        return errs
    for k in PAYLOAD_REQUIRED[t]:
        if k not in payload:
            errs.append("payload да '%s' йўқ (%s)" % (k, t))
    if errs:
        return errs
    if t == "task_result":
        if payload["confidence"] not in CONFIDENCE:
            errs.append("confidence нотўғри: %s" % payload["confidence"])
        if not isinstance(payload["sources"], list):
            errs.append("sources рўйхат эмас")
        if not isinstance(payload["assumptions"], list):
            errs.append("assumptions рўйхат эмас")
    if t == "review_verdict" and payload["verdict"] not in VERDICTS:
        errs.append("verdict нотўғри: %s" % payload["verdict"])
    if t == "error_report" and payload["category"] not in ERROR_CATEGORIES:
        errs.append("хато категорияси нотўғри: %s" % payload["category"])
    return errs
