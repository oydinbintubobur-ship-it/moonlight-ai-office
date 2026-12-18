# -*- coding: utf-8 -*-
"""Умумий билим базаси: агентлар фақат тасдиқланган ва муддати ўтмаган ёзувларни ўқийди."""
import datetime
import json
from pathlib import Path

from . import core


class KnowledgeBase:
    def __init__(self, path):
        self.path = Path(path)
        self.reload()

    def reload(self):
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.entries = {e["kb_id"]: e for e in data["entries"]}
        self.ignored = []  # (kb_id, сабаб): ишлатилмаган ёзувлар

    def _problem(self, e):
        if e.get("data_class") != core.DATA_CLASS:
            return "тест эмас"
        if e.get("status") != "approved":
            return "тасдиқланмаган (%s)" % e.get("status")
        vu = e.get("valid_until")
        if vu and datetime.date.fromisoformat(vu) < core.today():
            return "муддати ўтган (%s)" % vu
        return None

    def get(self, kb_id):
        e = self.entries.get(kb_id)
        if e is None:
            raise core.KBError("%s билим базасида топилмади" % kb_id)
        p = self._problem(e)
        if p:
            self.ignored.append((kb_id, p))
            raise core.KBError("%s ишлатилмайди: %s" % (kb_id, p))
        return e

    def usable(self, section=None):
        out = []
        for e in self.entries.values():
            if section and e["section"] != section:
                continue
            p = self._problem(e)
            if p:
                self.ignored.append((e["kb_id"], p))
            else:
                out.append(e)
        return out

    def prices_for(self, course_kb_id):
        return [e for e in self.usable("price") if e["data"].get("course_id") == course_kb_id]

    def course_by_text(self, text):
        low = text.lower()
        for e in self.usable("course"):
            if e["title"].lower() in low:
                return e
        return None
