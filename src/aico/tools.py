# -*- coding: utf-8 -*-
"""Инструментлар реестри: қайта уриниш ва 'circuit breaker'. Барча инструментлар СОХТА."""
from . import core


class FakeTrendTool:
    """Сохта 'тренд излаш' инструменти. fail=True бўлса, ишламайди."""

    def __init__(self):
        self.fail = False
        self.calls = 0

    def __call__(self, topic):
        self.calls += 1
        if self.fail:
            raise RuntimeError("TEST: сохта инструмент жавоб бермади")
        return ["TEST-тренд 1: қисқа видео форматида амалий маслаҳат",
                "TEST-тренд 2: мижоз саволларига жавоб форматидаги пост"]


class ToolRegistry:
    def __init__(self, store, max_retries=1):
        self.store = store
        self.tools = {}
        self.down = set()
        self.max_retries = max_retries

    def register(self, name, fn):
        self.tools[name] = fn

    def call(self, name, agent, task_id, *args, **kw):
        if name in self.down:
            self.store.log_error("tool_failure", "ўрта", task_id, agent,
                                 "Инструмент '%s' ўчирилган (circuit open): чақирув қилинмади" % name,
                                 "чақирув ўтказиб юборилди")
            raise core.ToolUnavailable("%s ўчирилган" % name)
        if name not in self.tools:
            self.store.log_error("tool_failure", "ўрта", task_id, agent,
                                 "Инструмент '%s' уланмаган (манба йўқ)" % name, "чақирув қилинмади")
            raise core.ToolUnavailable("%s уланмаган" % name)
        last = None
        for attempt in range(1, self.max_retries + 2):
            try:
                return self.tools[name](*args, **kw)
            except Exception as e:
                last = e
                more = attempt <= self.max_retries
                self.store.log_error("tool_failure", "ўрта", task_id, agent,
                                     "'%s' %d-уриниш хато: %s" % (name, attempt, e),
                                     "қайта уриниш" if more else "инструмент 'ўчирилган' деб белгиланди")
        self.down.add(name)
        raise core.ToolUnavailable("%s: %s" % (name, last))
