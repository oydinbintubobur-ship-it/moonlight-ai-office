# -*- coding: utf-8 -*-
"""AI CEO → AI Marketing → AI Creator занжири: сохта LLM ва сохта рендер билан (пулли/ташқи нарса йўқ)."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from aico import office, ready_works, telegram_bot  # noqa: E402


def wait(o, tid, want, t=15):
    end = time.time() + t
    while time.time() < end:
        s = next(x for x in o.snapshot()["tasks"] if x["id"] == tid)
        if s["status"] in want:
            return s
        time.sleep(0.1)
    raise AssertionError("кутилган ҳолат келмади: %s" % s["status"])


class FakeLLM(office.Office):
    calls = 0
    fail_first = False

    def _claude(self, system, user, timeout=240):
        FakeLLM.calls += 1
        if FakeLLM.fail_first and FakeLLM.calls == 1:
            raise RuntimeError("LLM вақтинча ишламади")
        if "AI CEO" in system:
            if "видео" in user:
                return {"intent": "video", "topic": "AI билан вақт тежаш", "plan": ["Marketing: бриф", "Creator: видео"], "reply": ""}
            if "пост" in user:
                return {"intent": "content", "topic": "пост", "plan": ["Marketing: матн"], "reply": ""}
            return {"intent": "answer", "topic": "", "plan": [], "reply": "Тайёр жавоб"}
        if "deliverable" in system:
            return {"deliverable": "ПОСТ 1: Салом! " + "матн " * 20}
        return {"angle": "Вақт тежаш", "audience": "тадбиркорлар", "key_message": "AI вақтингизни тежайди", "avoid": ["ваъда"], "hook_ideas": ["a", "b", "c"]}


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        office.DIR, office.TASKS = d, os.path.join(d, "tasks.json")
        FakeLLM.calls, FakeLLM.fail_first = 0, False
        self.saved = {}
        self.od = tempfile.mkdtemp()
        telegram_bot.OUT_DIR = self.od
        telegram_bot.plan_video = lambda topic: {"hook": "Кунига неча соат?", "points": [{"title": "Ҳисобот", "text": "тез ёзинг"}], "cta": "Синаб кўринг", "caption": "c", "hashtags": ["#ai"]}
        telegram_bot.render_video = lambda plan, out: open(out, "wb").write(b"0" * 200000)
        telegram_bot.probe_video = lambda p: {"ok": True, "w": 1080, "h": 1920, "dur": 15.0, "audio": True}
        ready_works._save_video = lambda tid, v: self.saved.__setitem__(tid, v)

    def test_video_chain(self):
        o = FakeLLM()
        t = o.submit("15 сонияли видео тайёрла")
        s = wait(o, t["id"], ("done", "error"))
        self.assertEqual(s["status"], "done", s)
        self.assertEqual(list(s["stages"]), ["ceo", "marketing", "creator"])
        self.assertTrue(all(v["status"] == "done" for v in s["stages"].values()))
        v = self.saved[t["id"]]
        self.assertEqual(v["status"], "ready")                       # жойланмайди: фақат «тайёр»
        self.assertTrue(os.path.getsize(v["path"]) > 100000)
        self.assertEqual({a["state"] for a in o.snapshot()["agents"]}, {"waiting"})

    def test_content_and_answer(self):
        o = FakeLLM()
        a = wait(o, o.submit("3 та пост ёз")["id"], ("done", "error"))
        self.assertEqual(a["status"], "done"); self.assertIn("ПОСТ 1", a["result"]); self.assertNotIn("creator", a["stages"])
        b = wait(o, o.submit("ҳолат қандай?")["id"], ("done", "error"))
        self.assertEqual(b["result"], "Тайёр жавоб")

    def test_error_then_retry(self):
        FakeLLM.fail_first = True
        o = FakeLLM()
        t = o.submit("видео тайёрла")
        s = wait(o, t["id"], ("error",))
        self.assertEqual([a["state"] for a in o.snapshot()["agents"]][0], "error")      # хато агент ҳолатида кўринади
        o.retry(t["id"])
        self.assertEqual(wait(o, t["id"], ("done",))["status"], "done")

    def test_restart_resumes_and_dedupes(self):
        o = FakeLLM()
        t = o.submit("видео тайёрла", ref="pc:X")
        self.assertEqual(o.submit("видео тайёрла", ref="pc:X")["id"], t["id"])      # дубль йўқ
        wait(o, t["id"], ("done",))
        o.tasks[-1]["status"] = "running"; o.tasks[-1]["stages"].pop("creator"); o._save()
        o2 = FakeLLM()
        self.assertEqual(wait(o2, t["id"], ("done",))["status"], "done")             # қолган жойидан давом этди
        self.assertEqual(len(o2.tasks), 1)

    def test_notify_called_once_and_failure_is_harmless(self):
        got = []
        o = FakeLLM(notify=lambda t: got.append((t["id"], t["status"], (t.get("meta") or {}).get("thread"))))
        t = o.submit("видео тайёрла", source="telegram", meta={"thread": 3})
        wait(o, t["id"], ("done",)); time.sleep(0.5)
        self.assertEqual(got, [(t["id"], "done", 3)])                                # бир марта ва тўғри топик билан
        def boom(task): raise RuntimeError("Telegram ўчиқ")
        o2 = FakeLLM(notify=boom)
        t2 = o2.submit("пост ёзиб бер")
        s = wait(o2, t2["id"], ("done",)); time.sleep(0.5)
        s = next(x for x in o2.snapshot()["tasks"] if x["id"] == t2["id"])
        self.assertEqual(s["status"], "done")                                         # юбориш хатоси вазифани бузмайди

    def test_rate_limit_and_validation(self):
        o = FakeLLM()
        with self.assertRaises(ValueError):
            o.submit("қиса")
        for i in range(office.MAX_PER_HOUR):
            o.submit("ҳолат қандай? №%d" % i)
        with self.assertRaises(ValueError):
            o.submit("яна битта топшириқ")

    def test_mixed_alphabet_detector(self):
        self.assertTrue(office.mixed_script({"hook": "Салом", "points": [{"title": "Ҳисобот", "text": "қoralamasini тез"}], "cta": "", "caption": ""}))
        self.assertFalse(office.mixed_script({"hook": "Салом", "points": [{"title": "AI", "text": "тез ёзинг"}], "cta": "Moonlight AI", "caption": "#ai"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
