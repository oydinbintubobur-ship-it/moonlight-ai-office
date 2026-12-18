# -*- coding: utf-8 -*-
"""Статус ўтишларини назорат қилувчи ягона жой."""
from . import core


def transition(store, task, new, actor, note=""):
    old = task["status"]
    tid = task["task_id"]
    try:
        role = core.ROLE_OF.get(actor)
        if role is None:
            raise core.PermissionDenied("Номаълум актор: %s" % actor)
        if new not in core.TRANSITIONS.get(old, set()):
            raise core.InvalidTransition("%s: %s → %s ўтиши мумкин эмас" % (tid, old, new))
        container = task.get("kind") == "container"
        allowed = new in core.RIGHTS[role] or (role == "ceo" and container and new == "In_Progress")
        if not allowed:
            raise core.PermissionDenied("%s (%s) '%s' статусини ўрнатиш ҳуқуқига эга эмас" % (actor, role, new))
        if old == "In_Progress" and new in ("Done", "Closed") and not container:
            raise core.InvalidTransition("%s: In_Progress → %s фақат умумий (container) вазифага рухсат" % (tid, new))
        if role == "worker" and actor != task["owner_agent"]:
            raise core.PermissionDenied("Ишчи агент фақат ўз вазифасига тега олади")
        if role == "reviewer":
            if actor == task["owner_agent"]:
                raise core.PermissionDenied("Агент ўз ишини текширолмайди")
            if actor != task.get("reviewer"):
                raise core.PermissionDenied("%s бу вазифанинг текширувчиси эмас" % actor)
        if new == "Awaiting_Approval" and not task["approval_required"]:
            raise core.InvalidTransition("%s: тасдиқ талаб қилинмайди" % tid)
        if new == "Done" and task["approval_required"] and task["approval_state"] != "approved":
            raise core.PolicyViolation("%s: тасдиқсиз 'Done' мумкин эмас" % tid, code="approval_missing")
    except core.AICompanyError as e:
        store.log_error("policy_violation", "ўрта", tid, actor, str(e), "ўтиш блокланди")
        raise
    task["status"] = new
    task["updated_at"] = core.iso()
    store.save_task(task)
    store.log_event(tid, "transition", actor, **{"from": old, "to": new, "note": note})
    return task
